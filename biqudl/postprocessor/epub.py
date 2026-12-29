"""EPUB 输出（ebooklib）：封面、目录、元数据，兼容 Calibre/常见阅读器。"""

from __future__ import annotations

import html as html_mod
import logging
import re
from pathlib import Path

from .common import PostProcessor, strip_leading_heading

__all__ = ["BuildEpub"]

log = logging.getLogger("biqudl.postprocessor.epub")


class BuildEpub(PostProcessor):
    """章节 -> .epub。"""

    name = "epub"
    ext = "epub"
    whole_book_only = True  # epub 是容器，分章模板无意义

    def run(self, info: dict, chapters: list[dict], output_path: Path,
            header: bool = True) -> Path:
        from ebooklib import epub

        title = info.get("title", "untitled")
        author = info.get("author", "") or "unknown"
        book_id = re.sub(r"\W", "", str(info.get("id", ""))) or "biqudl"

        book = epub.EpubBook()
        book.set_identifier(f"biqudl-{book_id}")
        book.set_title(title)
        book.set_language("zh")
        book.add_author(author)
        if self.write_description and info.get("description"):
            book.add_metadata("DC", "description", info["description"])

        items = []
        for ch in chapters:
            anchor = f"ch-{ch.get('index', 0):04d}"
            content = strip_leading_heading(ch)
            paras = "\n".join(
                f"<p>{html_mod.escape(line.strip())}</p>"
                for line in content.splitlines() if line.strip())
            c = epub.EpubHtml(
                title=ch["title"], file_name=f"{anchor}.xhtml", lang="zh")
            c.content = (
                f"<h2>{html_mod.escape(ch['title'])}</h2>\n{paras}")
            book.add_item(c)
            items.append(c)

        book.toc = items
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = ["nav"] + items

        # 封面（5.8）：og:image 存在时嵌入
        cover_url = info.get("cover")
        if cover_url:
            try:
                self._add_cover(book, cover_url)
            except Exception as e:
                log.warning("封面嵌入失败（跳过）: %s", e)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        epub.write_epub(str(output_path), book)
        return output_path

    @staticmethod
    def _add_cover(book, cover_url: str) -> None:
        """下载并嵌入封面。"""
        import urllib.request
        with urllib.request.urlopen(cover_url, timeout=15) as r:
            data = r.read()
        ext = "jpg" if data[:2] == b"\xff\xd8" else "png"
        book.set_cover(f"cover.{ext}", data)
