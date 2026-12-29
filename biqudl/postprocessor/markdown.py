"""Markdown 输出（含 YAML front-matter），可直接在 Obsidian 等阅读。"""

from __future__ import annotations

from pathlib import Path

from .common import PostProcessor, strip_leading_heading

__all__ = ["MergeToMarkdown"]


def _yaml_str(s: str) -> str:
    """YAML 安全字符串（引号包裹 + 转义）。"""
    return '"' + (s or "").replace("\\", "\\\\").replace('"', '\\"').replace(
        "\n", " ") + '"'


class MergeToMarkdown(PostProcessor):
    """章节 -> 单个 Markdown 文件（front-matter + ## 章节标题）。"""

    name = "md"
    ext = "md"
    supports_append = True

    def run(self, info: dict, chapters: list[dict], output_path: Path,
            header: bool = True) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            if header:
                f.write("---\n")
                f.write(f"title: {_yaml_str(info.get('title', ''))}\n")
                if info.get("author"):
                    f.write(f"author: {_yaml_str(info['author'])}\n")
                if self.write_description and info.get("description"):
                    f.write(f"description: {_yaml_str(info['description'])}\n")
                f.write("source: biqudl\n")
                f.write("---\n\n")
                f.write(f"# {info.get('title', '')}\n\n")
            for ch in chapters:
                content = strip_leading_heading(ch)
                # 章节标题升为二级标题，正文段落化
                body = "\n\n".join(
                    line.strip() for line in content.splitlines() if line.strip())
                f.write(f"## {ch['title']}\n\n{body}\n\n")
        return output_path

    def append(self, info: dict, chapters: list[dict], output_path: Path) -> Path:
        if not output_path.exists():
            return self.run(info, chapters, output_path)
        with open(output_path, "a", encoding="utf-8") as f:
            for ch in chapters:
                content = strip_leading_heading(ch)
                body = "\n\n".join(
                    line.strip() for line in content.splitlines() if line.strip())
                f.write(f"## {ch['title']}\n\n{body}\n\n")
        return output_path
