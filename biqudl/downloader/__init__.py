"""下载器选择（对应 yt-dlp downloader/__init__.py 的 get_suitable_downloader）。"""

from __future__ import annotations

import logging

__all__ = ["get_suitable_downloader"]

log = logging.getLogger("biqudl.downloader")


def get_suitable_downloader(params: dict | None = None):
    """按 --downloader 参数选择下载器：auto=有 aria2c 用 aria2c。"""
    from .external import Aria2cDownloader
    from .http import HttpDownloader

    params = params or {}
    name = params.get("downloader", "auto")

    if name == "aria2c" or (name == "auto" and Aria2cDownloader.available()):
        if not Aria2cDownloader.available():
            raise RuntimeError("--downloader aria2c 指定但 PATH 中没有 aria2c")
        log.debug("下载器: aria2c")
        return Aria2cDownloader(params)
    if name == "http":
        log.debug("下载器: http")
        return HttpDownloader(params)
    # auto 且无 aria2c
    log.debug("下载器: http（未检测到 aria2c）")
    return HttpDownloader(params)
