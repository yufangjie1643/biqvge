"""后处理链组装（对应 yt-dlp postprocessor/__init__.py 的取舍）。"""

from __future__ import annotations

import json
from pathlib import Path

from .adfilter import AdFilter
from .common import PostProcessor, format_output_path, strip_leading_heading
from .epub import BuildEpub
from .html import MergeToHtml
from .markdown import MergeToMarkdown
from .merge import MergeToTxt

__all__ = ["AdFilter", "PostProcessor", "format_output_path", "strip_leading_heading",
           "get_postprocessors", "write_info_json"]

_PROCESSORS: dict[str, type[PostProcessor]] = {
    "txt": MergeToTxt,
    "md": MergeToMarkdown,
    "html": MergeToHtml,
    "epub": BuildEpub,
}


def get_postprocessors(formats: list[str], write_description: bool = True) -> list[PostProcessor]:
    """按 --to 格式列表组装后处理链（顺序即执行顺序）。"""
    if isinstance(formats, str):
        formats = [f.strip() for f in formats.split(",") if f.strip()]
    chain: list[PostProcessor] = []
    for fmt in formats:
        fmt = fmt.strip().lower()
        if fmt == "json":
            continue  # info-json 由 write_info_json 单独处理
        cls = _PROCESSORS.get(fmt)
        if cls is None:
            raise ValueError(
                f"不支持的输出格式: {fmt}（可选: {', '.join(sorted(_PROCESSORS))}）")
        chain.append(cls(write_description=write_description))
    if not chain:
        raise ValueError("没有有效的输出格式")
    return chain


def write_info_json(info: dict, chapters: list[dict], output_path: Path) -> Path:
    """5.6：导出信息字典（对应 yt-dlp --write-info-json）。"""
    payload = {
        k: v for k, v in info.items() if k != "entries"
    }
    payload["chapters"] = [
        {"index": c.get("index"), "id": c.get("id"), "title": c.get("title"),
         "url": c.get("url")}
        for c in chapters
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path
