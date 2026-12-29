"""外部下载器：aria2c（对应 yt-dlp 的 downloader/external.py 的 Aria2cFD）。

对照 yt-dlp Aria2cFD._make_cmd 的关键设计：
  - --allow-overwrite=true / --auto-file-renaming=false / --always-resume=false
    幂等重跑，绝不产生 1.html.1 之类的鬼文件
  - 逐文件 out= 确定性命名（不是时间戳目录）
  - Popen().wait() 等待退出并检查产物，绝不轮询目录"猜"完成
  - 失败文件逐个补下（外层重试 + aria2c 自身 --max-tries）
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

from .common import chapter_id_from_url, parse_rate

__all__ = ["Aria2cDownloader"]

log = logging.getLogger("biqudl.downloader.aria2c")


class Aria2cDownloader:
    """用 aria2c 批量下载章节页到确定性缓存路径。"""

    EXE_NAME = "aria2c"

    def __init__(self, params: dict | None = None):
        params = params or {}
        self.workdir = Path(params.get("workdir", "cache"))
        self.concurrency = max(1, int(params.get("concurrent_fragments") or 12))
        self.retries = max(1, int(params.get("retries") or 3))
        self.rate_limit = params.get("max_download_limit")
        self.sleep = float(params.get("sleep_requests") or 0.0)
        self.exe = shutil.which(self.EXE_NAME) or self.EXE_NAME
        # 伪装请求头（--client profile / --user-agent）
        from ..network import build_headers
        self.headers = build_headers(params)
        # cookie（--cookies / --cookies-from-browser）导出给 aria2c
        self.cookie_file = self._export_cookies(params)

    def _export_cookies(self, params: dict) -> Path | None:
        """把 cookie 写成 Netscape 文件供 aria2c --load-cookies 使用。"""
        if not (params.get("cookies") or params.get("cookies_from_browser")):
            return None
        from .. import cookies as cookies_mod
        jar = cookies_mod.load_cookie_jar(params)
        if jar is None:
            return None
        dest = self.workdir / ".cookies.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        jar.save(dest, ignore_discard=True, ignore_expires=True)
        log.debug("已导出 %d 条 cookie 给 aria2c: %s（值不打印）", len(jar), dest.name)
        return dest

    @staticmethod
    def available() -> bool:
        return shutil.which("aria2c") is not None

    # ---- 与 HttpDownloader 一致的接口 ----

    def cache_path(self, book_id: str, url: str) -> Path:
        return self.workdir / book_id / f"{chapter_id_from_url(url)}.html"

    def is_downloaded(self, book_id: str, url: str) -> bool:
        return self._valid_file(self.cache_path(book_id, url))

    def download_chapters(
        self, book_id: str, urls: list[str], skip_existing: bool = True
    ) -> dict[str, Path]:
        """批量下载章节页，返回 {url: 本地路径}。失败的不出现在结果里。"""
        dest = self.workdir / book_id
        dest.mkdir(parents=True, exist_ok=True)

        todo = [u for u in urls if not (skip_existing and self.is_downloaded(book_id, u))]
        skipped = len(urls) - len(todo)
        if skipped:
            log.info("缓存命中 %d 章，跳过下载", skipped)

        # 分波执行：sleep_requests>0 时波间暂停（限速礼貌）
        waves = [
            todo[i:i + self.concurrency]
            for i in range(0, len(todo), self.concurrency)
        ] if todo else []
        for wi, wave in enumerate(waves):
            if wi and self.sleep:
                time.sleep(self.sleep)
            for attempt in range(1, self.retries + 1):
                # 首轮强制下载 wave 全部（skip_existing=False 语义：删存档则全量重下）；
                # 后续轮只补仍无效的
                if attempt == 1:
                    missing = list(wave)
                else:
                    missing = [u for u in wave if not self.is_downloaded(book_id, u)]
                if not missing:
                    break
                self._run_batch(dest, missing)
                still = [u for u in missing if not self.is_downloaded(book_id, u)]
                if still and attempt < self.retries:
                    wait = min(2 ** attempt * 0.5, 8.0)
                    log.warning("补下 %d 个失败文件（第 %d 次重试）%.1fs 后",
                                len(still), attempt, wait)
                    time.sleep(wait)

        # 最终校验（2.6）：存在 + 非空 + 像 HTML
        results: dict[str, Path] = {}
        missing_all: list[str] = []
        for u in urls:
            p = self.cache_path(book_id, u)
            if self._valid_file(p):
                results[u] = p
            else:
                missing_all.append(u)
        if missing_all:
            log.error("下载后校验失败 %d 个: %s…", len(missing_all), missing_all[:5])
        return results

    # ---- 内部 ----

    def _run_batch(self, dest: Path, urls: list[str]) -> None:
        input_file = dest / ".aria2_input.txt"
        lines = []
        for u in urls:
            lines.append(u)
            lines.append(f"  out={chapter_id_from_url(u)}.html")
        input_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        cmd = self._make_cmd(input_file, dest)
        log.debug("aria2c: %s", " ".join(cmd))
        try:
            proc = subprocess.run(
                cmd, capture_output=True, timeout=600, shell=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.error("aria2c 执行失败: %s", e)
            return
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", errors="replace")[-500:]
            log.warning("aria2c 退出码 %d: %s", proc.returncode, stderr.strip())

    def _make_cmd(self, input_file: Path, dest: Path) -> list[str]:
        """构造 aria2c 命令行（对照 yt-dlp Aria2cFD._make_cmd）。"""
        cmd = [
            self.exe,
            "--no-conf",
            "--auto-save-interval=10",
            "--console-log-level=warn",
            "--summary-interval=0",
            "--download-result=hide",
            "--http-accept-gzip=true",
            "--file-allocation=none",
            "-x16", f"-j{self.concurrency}", "-s16",
            "--min-split-size", "1M",
            f"--max-tries={self.retries}",
            "--retry-wait=1",
            "--timeout=15",
            # 不允许改变的幂等性保证（同 yt-dlp）
            "--allow-overwrite=true",
            "--always-resume=false",
            "--auto-file-renaming=false",
            "--force-save=false",
        ]
        if self.headers:
            for key, val in self.headers.items():
                cmd.append(f"--header={key}: {val}")
        if self.cookie_file is not None:
            cmd.append(f"--load-cookies={self.cookie_file}")
        if self.rate_limit:
            cmd.append(f"--max-overall-download-limit={parse_rate(self.rate_limit)}")
        # aria2c 会裁剪路径首尾空格，加 ./ 前缀规避（yt-dlp 同款 workaround）
        cmd += ["--dir", self._aria2_dir(dest)]
        cmd += ["--input-file", str(input_file)]
        return cmd

    @staticmethod
    def _aria2_dir(dest: Path) -> str:
        s = str(dest)
        s = s if os.path.isabs(s) else f".{os.sep}{s}"
        return s + os.sep

    @staticmethod
    def _valid_file(p: Path) -> bool:
        try:
            return p.exists() and p.stat().st_size > 0 and "<" in p.read_text(
                encoding="utf-8", errors="replace")[:2000]
        except OSError:
            return False
