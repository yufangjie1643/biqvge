"""核心编排器（对应 yt-dlp 的 YoutubeDL.py）。

流水线：extract → filter → download → postprocess → archive
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from .extractor import get_extractor_for
from .extractor.common import NovelInfoExtractor
from .downloader import get_suitable_downloader
from .downloader.common import valid_html_file
from .postprocessor.adfilter import AdFilter
from .postprocessor.common import format_output_path

__all__ = ["BiqugeDL", "parse_chapter_ranges"]


def parse_chapter_ranges(spec: str) -> list[tuple[int, int | None]]:
    """解析 '1-100,200-' 为 [(1,100),(200,None)]。"""
    ranges: list[tuple[int, int | None]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(\d+)?\s*-\s*(\d+)?$", part)
        if m and (m.group(1) or m.group(2)):
            start = int(m.group(1)) if m.group(1) else 1
            end = int(m.group(2)) if m.group(2) else None
            ranges.append((start, end))
        elif part.isdigit():
            n = int(part)
            ranges.append((n, n))
        else:
            raise ValueError(f"无法解析章节范围: {part!r}")
    return ranges


class BiqugeDL:
    """书籍下载编排器。params 由 cli 解析得到，键与命令行选项同名。"""

    def __init__(self, params: dict[str, Any] | None = None):
        self.params = params or {}
        self.log = logging.getLogger("biqudl")

    # ---- 流水线 ----

    def run(self, urls: list[str]) -> int:
        """处理一批书籍 URL，返回退出码（0 全成功 / 1 部分失败 / 2 全失败）。"""
        if not urls:
            self.log.error("没有可处理的 URL")
            return 2

        results = [self.process_url(url) for url in urls]
        ok = sum(1 for r in results if r["ok"])
        self.log.info("完成 %d/%d 本书", ok, len(results))

        self._write_report(results)

        if ok == len(results):
            return 0
        return 1 if ok else 2

    def _write_report(self, results: list[dict]) -> None:
        """6.3：运行报告（json），供无人值守巡检。"""
        report_path = self.params.get("write_report")
        if not report_path:
            return
        import json
        from datetime import datetime, timezone
        ok = sum(1 for r in results if r["ok"])
        payload = {
            "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "books_total": len(results),
            "books_ok": ok,
            "books_failed": len(results) - ok,
            "results": results,
        }
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.log.info("运行报告已写入: %s", path)

    def process_url(self, url: str) -> dict:
        """单本书的流水线。返回结构化结果（供报告）。"""
        result: dict = {"url": url, "ok": False, "title": None, "extractor": None,
                        "chapters_total": 0, "chapters_new": 0, "outputs": [],
                        "missing": [], "error": None, "skipped": False}
        self.log.info("开始处理: %s", url)
        try:
            info = self.extract(url)
            result["title"] = info.get("title")
            result["extractor"] = info.get("extractor")
            entries = self.filter_entries(info)
            result["chapters_total"] = len(entries)
            if not entries:
                self.log.error("没有可下载的章节: %s", url)
                result["error"] = "没有可下载的章节"
                return result

            book_id = str(info.get("id", "book"))
            archived = self._load_archive(book_id)
            new_entries = [e for e in entries if e["id"] not in archived]
            result["chapters_new"] = len(new_entries)

            template = self.params.get("output", "output/%(title)s.%(ext)s")
            out = format_output_path(template, info, ext="txt")
            update_mode = (
                self.params.get("update") and bool(archived) and out.exists()
                and not re.search(r"%\(chapter_(?:index|title)\)", template)
            )

            if update_mode:
                # --update：只下新章，追加到已有输出
                if not new_entries:
                    self.log.info("《%s》无新增章节，跳过", info.get("title"))
                    result.update(ok=True, skipped=True)
                    return result
                self.log.info("追新模式：%d 新 / %d 总", len(new_entries), len(entries))
                files = self.download(info, new_entries, skip_ids=set())
                outputs, missing = self.postprocess(
                    info, new_entries, files, append_to=out)
            else:
                # 常规模式：全量处理（存档用于避免重复下载）
                skip_ids = archived if self.params.get("download_archive") else set()
                files = self.download(info, entries, skip_ids=skip_ids)
                outputs, missing = self.postprocess(info, entries, files)

            self.record_archive(info, new_entries)
            result.update(ok=True, outputs=[str(p) for p in outputs],
                          missing=missing)
            self.log.info("处理完成: %s（%d 章，缺失 %d）",
                          info.get("title", url), len(entries), len(missing))
            return result
        except Exception as e:
            self.log.exception("处理失败: %s", url)
            result["error"] = str(e)
            return result

    # ---- 各阶段 ----

    def extract(self, url: str) -> dict[str, Any]:
        """选择提取器并提取书籍信息字典。"""
        ie_cls = get_extractor_for(url)
        if ie_cls is None:
            raise LookupError(f"没有能处理该 URL 的提取器: {url}")
        self.log.info("使用提取器: %s", ie_cls.IE_NAME)
        # 提取器走同一个 params 化 Fetcher（伪装 + cookie）
        from .network import Fetcher
        ie: NovelInfoExtractor = ie_cls(fetcher=Fetcher(self.params).fetch_text)
        info = ie.extract(url)
        self.log.info("《%s》 %s 共 %d 章",
                      info.get("title"), info.get("author") or "",
                      len(info.get("entries", [])))
        self._ie = ie  # download 阶段解析章节页要用
        return info

    def filter_entries(self, info: dict[str, Any]) -> list[dict[str, Any]]:
        """按章节范围过滤 entries（--chapter-range / --start-at / --stop-at）。"""
        entries = info.get("entries", [])
        p = self.params

        spec = p.get("chapter_range")
        ranges = parse_chapter_ranges(spec) if spec else None
        start_at = p.get("start_at")
        stop_at = p.get("stop_at")

        def keep(e: dict) -> bool:
            idx = int(e.get("index", 0))
            if start_at is not None and idx < start_at:
                return False
            if stop_at is not None and idx > stop_at:
                return False
            if ranges is not None:
                return any(
                    idx >= s and (t is None or idx <= t) for s, t in ranges
                )
            return True

        kept = [e for e in entries if keep(e)]
        if len(kept) != len(entries):
            self.log.info("章节范围过滤: %d -> %d 章", len(entries), len(kept))
        return kept

    def download(self, info: dict, entries: list[dict[str, Any]],
                 skip_ids: set[str] | None = None) -> dict[str, Path]:
        """下载章节页（含子分页链式跟随），返回 {url: 本地路径}。

        skip_ids: 已在下载存档中的章节 id —— 其缓存有效则跳过下载（2.3）；
                  缓存失效仍会补下，保证合并内容完整。
        """
        book_id = str(info.get("id", "book"))
        skip_ids = skip_ids or set()
        downloader = get_suitable_downloader(self.params)
        ie = getattr(self, "_ie", None)

        def can_skip(url: str, ch_id: str | None) -> bool:
            if not valid_html_file(downloader.cache_path(book_id, url)):
                return False
            if self.params.get("download_archive"):
                # 存档模式：只有存档内的才允许跳过（删存档则全量重下）
                return ch_id in skip_ids
            return True

        files: dict[str, Path] = {}
        to_fetch: list[str] = []
        for e in entries:
            if can_skip(e["url"], e["id"]):
                files[e["url"]] = downloader.cache_path(book_id, e["url"])
            else:
                to_fetch.append(e["url"])
        if to_fetch:
            files.update(
                downloader.download_chapters(book_id, to_fetch, skip_existing=False))

        # 链式跟随同章子分页：每轮解析已下载页的 next_href，补下新页
        main_of = {e["url"]: e["url"] for e in entries}
        visited = set(files)
        for _round in range(20):  # 防御：子分页链不应超过 20 层
            if ie is None:
                break
            new_urls: list[str] = []
            for url in list(files):
                if not self._same_chapter_subpage(url, main_of) and url not in main_of:
                    continue
                try:
                    page = ie.parse_chapter_page(
                        files[url].read_text(encoding="utf-8"), url, title="")
                except Exception:
                    continue
                nxt = page.get("next_href")
                if not nxt or nxt in visited:
                    continue
                if self._same_chapter_subpage(nxt, main_of):
                    new_urls.append(nxt)
            new_urls = [u for u in dict.fromkeys(new_urls)]
            if not new_urls:
                break
            visited.update(new_urls)
            got = downloader.download_chapters(
                book_id, new_urls, skip_existing=not self.params.get("download_archive"))
            files.update(got)
            self.log.info("子分页第 %d 轮: 发现 %d，下载 %d",
                          _round + 1, len(new_urls), len(got))
        return files

    @staticmethod
    def _same_chapter_subpage(url: str, main_of: dict[str, str]) -> bool:
        """url 是否为某主章节页的同章子分页（10.html 的子分页 10_2.html）。"""
        n = re.search(r"/(\d+)(?:_(\d+))?\.html?$", url)
        if not n or not n.group(2):  # 必须带 _M 后缀才是子分页
            return False
        ch = n.group(1)
        return any(re.search(rf"/{ch}\.html?$", main) for main in main_of)

    def postprocess(self, info: dict, entries: list[dict], files: dict[str, Path],
                    append_to: Path | None = None) -> tuple[list[Path], list[str]]:
        """解析正文 -> 过滤广告 -> 后处理链输出（--to 可多格式）。

        返回 (输出文件列表, 缺失章节 URL 列表)。
        """
        ie = getattr(self, "_ie", None)
        adfilter = AdFilter()
        chapters: list[dict] = []
        missing: list[str] = []
        for e in entries:
            paths = self._chapter_files(e["url"], files)
            if not paths:
                missing.append(e["url"])
                continue
            parts = []
            for p in paths:
                page = ie.parse_chapter_page(
                    p.read_text(encoding="utf-8"), e["url"], title=e["title"])
                parts.append(page["content"])
            content = adfilter.run("\n".join(parts))
            if not content.strip():
                # 空正文 = 页面结构变了/抓到错误页/被反爬，不能假装成功
                missing.append(e["url"])
                continue
            chapters.append({"index": e["index"], "title": e["title"],
                             "id": e["id"], "url": e["url"], "content": content})

        if missing:
            self.log.warning("%d 章缺失正文: %s…", len(missing), missing[:5])
        if not chapters:
            raise RuntimeError("没有成功获取任何章节正文")

        from .postprocessor import get_postprocessors, write_info_json

        template = self.params.get("output", "output/%(title)s.%(ext)s")
        formats = self.params.get("to") or ["txt"]
        write_desc = self.params.get("write_description", True)
        chain = get_postprocessors(formats, write_description=write_desc)
        per_chapter = bool(re.search(r"%\(chapter_(?:index|title)\)", template))
        outputs: list[Path] = []

        if append_to is not None:
            # 追加模式（--update）：只支持 supports_append 的格式
            for pp in chain:
                if not pp.supports_append:
                    raise RuntimeError(
                        f"--update 追加模式不支持 {pp.name} 格式"
                        f"（支持: txt, md）；请去掉 --update 或换格式")
                out = format_output_path(template, info, ext=pp.ext)
                pp.append(info, chapters, out)
                outputs.append(out)
                self.log.info("已追加 %d 章到 [%s]: %s", len(chapters), pp.name, out)
        elif per_chapter:
            # 分章输出模式
            for pp in chain:
                if pp.whole_book_only:
                    raise RuntimeError(
                        f"{pp.name} 是整本格式，不能用含 chapter 字段的输出模板")
                for ch in chapters:
                    out = format_output_path(template, info, ext=pp.ext, chapter=ch)
                    pp.run(info, [ch], out, header=False)
                    outputs.append(out)
            self.log.info("已输出 %d 章 × %d 格式", len(chapters), len(chain))
        else:
            # 整本输出模式（--to 可多格式并行）
            for pp in chain:
                out = format_output_path(template, info, ext=pp.ext)
                pp.run(info, chapters, out)
                outputs.append(out)
                self.log.info("已输出 [%s]: %s", pp.name, out)

        if self.params.get("write_info_json") or "json" in formats:
            out = format_output_path(template, info, ext="info.json")
            write_info_json(info, chapters, out)
            outputs.append(out)
            self.log.info("已输出 [info-json]: %s", out)

        return outputs, missing

    def _chapter_files(self, main_url: str, files: dict[str, Path]) -> list[Path]:
        """本章的全部文件（主页面 + 子分页），按分页顺序。"""
        m = re.search(r"/(\d+)\.html?$", main_url)
        if not m:
            return [files[main_url]] if main_url in files else []
        ch = m.group(1)
        out: list[tuple[int, Path]] = []
        if main_url in files:
            out.append((0, files[main_url]))
        for url, path in files.items():
            mm = re.search(rf"/{ch}_(\d+)\.html?$", url)
            if mm:
                out.append((int(mm.group(1)), path))
        out.sort(key=lambda x: x[0])
        return [p for _, p in out]

    # ---- 下载存档（2.3 / 2.4） ----

    def _load_archive(self, book_id: str) -> set[str]:
        """读取下载存档中本书已完成的章节 id 集合。"""
        archive = self.params.get("download_archive")
        if not archive:
            return set()
        path = Path(archive)
        if not path.exists():
            return set()
        done: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[0] == "biqudl" and parts[1] == book_id:
                done.add(parts[2])
        return done

    def record_archive(self, info: dict, entries: list[dict]) -> None:
        """写入下载存档（格式同 yt-dlp：每行一条记录）。"""
        archive = self.params.get("download_archive")
        if not archive:
            return
        book_id = str(info.get("id", "book"))
        if not entries:
            return
        with open(archive, "a", encoding="utf-8") as f:
            for e in entries:
                f.write(f"biqudl {book_id} {e['id']}\n")
        self.log.info("存档已更新: %s（+%d 条）", archive, len(entries))
