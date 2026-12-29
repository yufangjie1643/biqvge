"""单文件 HTML 输出：内嵌 CSS、章节目录跳转、深色模式，离线可读。"""

from __future__ import annotations

import html as html_mod
from pathlib import Path

from .common import PostProcessor, strip_leading_heading

__all__ = ["MergeToHtml"]

_CSS = """
:root {
  --bg: #faf8f3; --fg: #2c2c2c; --muted: #8a8578; --accent: #8b5e34;
  --border: #e5e0d5; --card: #ffffff;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #16181d; --fg: #d6d3cd; --muted: #7a766c; --accent: #c99a6a;
    --border: #2b2e35; --card: #1e2127;
  }
}
[data-theme="dark"] {
  --bg: #16181d; --fg: #d6d3cd; --muted: #7a766c; --accent: #c99a6a;
  --border: #2b2e35; --card: #1e2127;
}
[data-theme="light"] {
  --bg: #faf8f3; --fg: #2c2c2c; --muted: #8a8578; --accent: #8b5e34;
  --border: #e5e0d5; --card: #ffffff;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--fg);
  font-family: "Source Han Serif SC", "Noto Serif CJK SC", Georgia, serif;
  line-height: 1.95; transition: background .3s, color .3s;
}
.wrap { max-width: 46rem; margin: 0 auto; padding: 2rem 1.25rem 6rem; }
header.book { text-align: center; margin-bottom: 3rem; }
header.book h1 { font-size: 1.9rem; margin: .3em 0; color: var(--accent); }
header.book .meta { color: var(--muted); font-size: .95rem; }
header.book .desc {
  margin: 1.25rem auto 0; max-width: 38rem; text-align: left;
  background: var(--card); border: 1px solid var(--border);
  border-radius: 10px; padding: .9rem 1.2rem; font-size: .92rem;
}
nav.toc {
  background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 1rem 1.4rem; margin-bottom: 3rem; columns: 2; column-gap: 2rem;
}
nav.toc a { color: var(--fg); text-decoration: none; display: block;
  padding: .18rem 0; font-size: .93rem; }
nav.toc a:hover { color: var(--accent); }
section.chapter { margin-bottom: 4rem; }
section.chapter h2 {
  font-size: 1.35rem; color: var(--accent); border-bottom: 1px solid var(--border);
  padding-bottom: .5rem; margin-bottom: 1.5rem;
}
section.chapter p { text-indent: 2em; margin: 0 0 1em; }
a.top {
  position: fixed; right: 1.25rem; bottom: 1.25rem; width: 2.6rem; height: 2.6rem;
  border-radius: 50%; background: var(--accent); color: var(--bg);
  display: flex; align-items: center; justify-content: center;
  text-decoration: none; font-size: 1.2rem; opacity: .85;
}
button.theme {
  position: fixed; left: 1.25rem; bottom: 1.25rem; border: 1px solid var(--border);
  background: var(--card); color: var(--fg); border-radius: 999px;
  padding: .55rem 1.1rem; cursor: pointer; font-size: .9rem;
}
footer { text-align: center; color: var(--muted); font-size: .85rem; margin-top: 4rem; }
"""

_JS = """
(function () {
  var root = document.documentElement;
  var key = 'biqudl-theme';
  var saved = localStorage.getItem(key);
  if (saved) root.setAttribute('data-theme', saved);
  document.addEventListener('DOMContentLoaded', function () {
    var btn = document.querySelector('button.theme');
    if (btn) btn.addEventListener('click', function () {
      var cur = root.getAttribute('data-theme') ||
        (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
      var next = cur === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      localStorage.setItem(key, next);
    });
  });
})();
"""


class MergeToHtml(PostProcessor):
    """章节 -> 单个 .html 文件（目录跳转 + 深色模式）。"""

    name = "html"
    ext = "html"
    whole_book_only = False

    def run(self, info: dict, chapters: list[dict], output_path: Path,
            header: bool = True) -> Path:
        title = html_mod.escape(info.get("title", ""))
        author = html_mod.escape(info.get("author", "") or "")
        desc = html_mod.escape(info.get("description", "") or "")

        toc_items = []
        sections = []
        for ch in chapters:
            anchor = f"ch-{ch.get('index', 0):04d}"
            ch_title = html_mod.escape(ch["title"])
            toc_items.append(f'<a href="#{anchor}">{ch_title}</a>')
            content = strip_leading_heading(ch)
            paras = []
            for line in content.splitlines():
                line = line.strip()
                if line:
                    paras.append(f"<p>{html_mod.escape(line)}</p>")
            sections.append(
                f'<section class="chapter" id="{anchor}">'
                f"<h2>{ch_title}</h2>\n" + "\n".join(paras) + "\n</section>")

        desc_block = f'<div class="desc">{desc}</div>' if desc else ""
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="wrap">
<header class="book" id="top">
  <h1>{title}</h1>
  <div class="meta">{author}</div>
  {desc_block}
</header>
<nav class="toc">
{chr(10).join(toc_items)}
</nav>
{chr(10).join(sections)}
<footer>由 biqudl 生成</footer>
</div>
<a class="top" href="#top" title="回到顶部">↑</a>
<button class="theme" type="button">🌓 主题</button>
<script>{_JS}</script>
</body>
</html>
"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8")
        return output_path
