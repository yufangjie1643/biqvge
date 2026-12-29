"""HTTP 下载器（对应 yt-dlp 的 downloader/http.py 的职责）。

确定性文件名：cache/<book_id>/<chapter_id>.html（幂等重跑，不再有时间戳目录）。
章节子分页（N_M.html）由 core 流水线链式跟随。
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from ..network import Fetcher
from .common import chapter_id_from_url, parse_rate, valid_html_file

__all__ = ["HttpDownloader", "chapter_id_from_url"]

log = logging.getLogger("biqudl.downloader")


class HttpDownloader:
    """并发抓取章节页到本地缓存目录。"""

    def __init__(self, params: dict | None = None):
        params = params or {}
        self.workdir = Path(params.get("workdir", "cache"))
        self.concurrency = max(1, int(params.get("concurrent_fragments") or 12))
        self.sleep = float(params.get("sleep_requests") or 0.0)
        self.rate_limit = parse_rate(params.get("max_download_limit"))
        self._sent = 0  # 简单限速记账
        # 统一走 network.Fetcher：profile 伪装 + cookie + 反爬退避
        self.fetcher = Fetcher({**params, "sleep_requests": 0.0})

    def cache_path(self, book_id: str, url: str) -> Path:
        return self.workdir / book_id / f"{chapter_id_from_url(url)}.html"

    def is_downloaded(self, book_id: str, url: str) -> bool:
        return valid_html_file(self.cache_path(book_id, url))

    def download_chapters(
        self, book_id: str, urls: list[str], skip_existing: bool = True
    ) -> dict[str, Path]:
        """并发下载章节页，返回 {url: 本地路径}。失败的 URL 不出现在结果中。"""
        todo = [
            u for u in urls
            if not (skip_existing and self.is_downloaded(book_id, u))
        ]
        skipped = len(urls) - len(todo)
        if skipped:
            log.info("缓存命中 %d 章，跳过下载", skipped)

        results: dict[str, Path] = {}
        for u in urls:
            if self.is_downloaded(book_id, u):
                results[u] = self.cache_path(book_id, u)

        if todo:
            with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
                futures = {
                    pool.submit(self._download_one, book_id, u): u for u in todo
                }
                for fut in as_completed(futures):
                    u = futures[fut]
                    try:
                        results[u] = fut.result()
                    except Exception as e:
                        log.error("下载失败: %s — %s", u, e)

        # 最终校验（2.6）
        bad = [u for u in urls if u not in results or not valid_html_file(results[u])]
        if bad:
            log.error("下载后校验失败 %d 个: %s…", len(bad), bad[:5])
            for u in bad:
                results.pop(u, None)
        return results

    def _download_one(self, book_id: str, url: str) -> Path:
        if self.sleep:  # 请求间隔（线程池内串行化节奏）
            time.sleep(self.sleep)
        dest = self.cache_path(book_id, url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        html = self.fetcher.fetch_text(url)
        if not html.strip():
            raise RuntimeError("空响应")
        if self.rate_limit:
            self._sent += len(html)
            # 简单配速：按累计字节数估时
            expected = self._sent / self.rate_limit
            elapsed = getattr(self, "_t0", None)
            if elapsed is None:
                self._t0 = time.monotonic()
                elapsed = self._t0
            ahead = expected - (time.monotonic() - self._t0)
            if ahead > 0:
                time.sleep(min(ahead, 5.0))
        dest.write_text(html, encoding="utf-8")
        return dest
