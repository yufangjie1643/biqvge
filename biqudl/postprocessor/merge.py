"""合并章节为整本书文本（txt）。"""

from __future__ import annotations

from pathlib import Path

from .common import PostProcessor, format_output_path, strip_leading_heading

__all__ = ["MergeToTxt", "format_output_path"]


class MergeToTxt(PostProcessor):
    """把章节列表合并写为一个 txt。"""

    name = "txt"
    ext = "txt"
    supports_append = True

    def __init__(self, write_description: bool = True, write_header: bool = True):
        super().__init__(write_description)
        self.write_header = write_header

    def run(self, info: dict, chapters: list[dict], output_path: Path,
            header: bool | None = None) -> Path:
        """chapters: [{'index', 'title', 'content'}]，content 已过 AdFilter。"""
        use_header = self.write_header if header is None else header
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            if use_header:
                f.write(f"小说标题: {info.get('title', '')}\n")
                if info.get("author"):
                    f.write(f"小说作者: {info['author']}\n")
                if self.write_description and info.get("description"):
                    f.write(f"小说简介: {info['description']}\n")
                f.write("=" * 50 + "\n\n")
            for ch in chapters:
                content = strip_leading_heading(ch)
                f.write(f"{ch['title']}\n\n{content}\n\n")
                if use_header:
                    f.write("=" * 50 + "\n\n")
        return output_path

    def append(self, info: dict, chapters: list[dict], output_path: Path) -> Path:
        """追加模式（--update）：新章接到已有文件末尾。"""
        if not output_path.exists():
            return self.run(info, chapters, output_path)
        with open(output_path, "a", encoding="utf-8") as f:
            for ch in chapters:
                content = strip_leading_heading(ch)
                f.write(f"{ch['title']}\n\n{content}\n\n")
                f.write("=" * 50 + "\n\n")
        return output_path

    # 兼容旧引用
    _strip_leading_heading = staticmethod(strip_leading_heading)
