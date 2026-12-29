"""后处理器基类（对应 yt-dlp 的 postprocessor/common.py）。

一个 PostProcessor 只做一件事：把 (info, chapters) 变成一个输出文件。
core 按 --to 组装链，逐个执行；格式可多选（--to txt,epub）。
"""

from __future__ import annotations

import re
from pathlib import Path

from ..utils import sanitize_filename

__all__ = ["PostProcessor", "format_output_path", "strip_leading_heading"]

# 首行重复章节标题的模式（如 bcea 正文以 '第828章神魂分离' 开头）
_LEADING_HEADING = re.compile(r"^\s*第\s*[0-9零一二三四五六七八九十百千]+\s*章")


def strip_leading_heading(ch: dict) -> str:
    """去掉正文首行与章节标题重复的标题行。"""
    content = ch.get("content", "").strip()
    first, _, rest = content.partition("\n")
    if _LEADING_HEADING.match(first) and len(first.strip()) <= 30:
        return rest.strip()
    return content


def format_output_path(template: str, info: dict, ext: str = "txt",
                       chapter: dict | None = None) -> Path:
    """按 -o 模板渲染输出路径。字段: title/id/author/ext/chapter_index/chapter_title。"""
    values = {
        "title": sanitize_filename(info.get("title", "untitled")),
        "id": sanitize_filename(str(info.get("id", ""))),
        "author": sanitize_filename(info.get("author", "") or "unknown"),
        "ext": ext,
        "chapter_index": 0,
        "chapter_title": "",
    }
    if chapter:
        values["chapter_index"] = int(chapter.get("index", 0))
        values["chapter_title"] = sanitize_filename(chapter.get("title", ""))

    # 支持 %(name)s 与 %(chapter_index)04d
    class _Dict(dict):
        def __missing__(self, key):
            raise KeyError(f"输出模板字段未知: {key}")

    path = template % _Dict(values)
    return Path(path)


class PostProcessor:
    """输出格式处理器基类。

    name            格式名（--to 的取值）
    ext             输出扩展名
    supports_append 是否支持追加模式（--update）
    whole_book_only 是否只能整本输出（如 epub；分章模板时报错）
    """

    name = "base"
    ext = "txt"
    supports_append = False
    whole_book_only = False

    def __init__(self, write_description: bool = True):
        self.write_description = write_description

    def run(self, info: dict, chapters: list[dict], output_path: Path,
            header: bool = True) -> Path:
        """写出一个输出文件。header=False 时省略书级头部（分章模式）。"""
        raise NotImplementedError(f"{type(self).__name__} 未实现 run")

    def append(self, info: dict, chapters: list[dict], output_path: Path) -> Path:
        """追加模式（--update）：新章接到已有文件末尾。默认回退为全量重写。"""
        if not output_path.exists():
            return self.run(info, chapters, output_path)
        raise NotImplementedError(f"{type(self).__name__} 不支持追加模式")
