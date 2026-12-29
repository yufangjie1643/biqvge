"""下载器公共设施（对应 yt-dlp downloader/common.py 的少量借鉴）。"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

__all__ = ["chapter_id_from_url", "parse_rate", "valid_html_file"]


def chapter_id_from_url(url: str) -> str:
    """章节 URL -> 章节 id（含子分页后缀）：.../10_2.html -> 10_2"""
    name = Path(urlparse(url).path).name
    return re.sub(r"\.html?$", "", name) or "index"


def parse_rate(rate: str | float | int | None) -> float | None:
    """'500K'/'2M'/'1024' -> 字节/秒。"""
    if rate in (None, ""):
        return None
    if isinstance(rate, (int, float)):
        return float(rate)
    m = re.match(r"^\s*([\d.]+)\s*([KMG]?)\s*$", str(rate), re.IGNORECASE)
    if not m:
        raise ValueError(f"无法解析限速: {rate!r}")
    mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[m.group(2).upper()]
    return float(m.group(1)) * mult


def valid_html_file(p: Path) -> bool:
    """下载产物校验（2.6）：存在 + 非空 + 内容像 HTML。"""
    try:
        return (
            p.exists()
            and p.stat().st_size > 0
            and "<" in p.read_text(encoding="utf-8", errors="replace")[:2000]
        )
    except OSError:
        return False
