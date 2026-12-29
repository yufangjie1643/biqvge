"""通用笔趣阁模板提取器（GenericNovelIE）。

基于真实站点存档（bcea.cc / bie5.cc 等笔趣阁镜像）定型：
  - 元信息: og:novel:book_name / og:novel:author / og:description
  - 目录:   <div class="listmain"><dl><dd><a href="/kan/94854/N.html">第X章</a>
            （含 <span class="dd_hide"> 折叠区；分页目录合并）
  - 正文:   <div id="chaptercontent" class="Readarea ReadAjax_content">
  - 章节子分页: N.html 的"下一章"指向 N_M.html（同章续页），需跟随合并

站点差异钩子（4.4）：子类只需覆盖下列类属性/方法即可接入新站——
  META_TITLE_KEYS / META_AUTHOR_KEYS / META_DESC_KEYS  元信息来源
  CONTENT_CANDIDATES                                   正文容器打分表
  CHAPTER_HREF_RE / TOC_PAGE_RE                        链接模式
  _clean_page_title / _extract_meta                    标题模板与元信息
"""

from __future__ import annotations

import html as html_mod
import logging
import re

from . import register_extractor
from .common import NO_DEFAULT, NovelInfoExtractor

log = logging.getLogger("biqudl.extractor.generic")


@register_extractor
class GenericNovelIE(NovelInfoExtractor):
    IE_NAME = "generic"
    _VALID_URL = r"^https?://"
    IS_GENERIC = True

    # ---- 可覆盖钩子（4.4） ----

    META_TITLE_KEYS = ["og:novel:book_name", "og:title", "twitter:title"]
    META_AUTHOR_KEYS = ["og:novel:author", "author", "book_author"]
    META_DESC_KEYS = ["og:description", "description", "twitter:description"]

    # 正文容器候选（按优先级排；打分取最优）
    CONTENT_CANDIDATES = [
        ("id", "chaptercontent"),
        ("id", "booktxt"),
        ("id", "content"),
        ("id", "nr1"),
        ("id", "htmlcontent"),
        ("class", "Readarea"),
        ("class", "read-content"),
        ("class", "chapter-content"),
        ("class", "showtxt"),
    ]

    # 章节链接：书目录前缀 + 数字.html（N.html 是章节，N_M.html 是子分页）
    CHAPTER_HREF_RE = re.compile(r"^(?:.*/)?(\d+)\.html$")
    # 目录分页链接（list2.html / index_2.html 等）
    TOC_PAGE_RE = re.compile(
        r"^(?:.*/)?(?:list|index|mulu)\w*_?\d*\.html$", re.IGNORECASE)
    # 章节标题启发：'第一章 梦' / '序章' / '后记' 等
    CH_TITLE_RE = re.compile(
        r"^(第[0-9零一二三四五六七八九十百千]+[章节回卷]|序章|楔子|前言|后记|番外|"
        r"卷[0-9一二三四五六七八九十])")

    # ---- 书籍页 ----

    def real_extract(self, url: str) -> dict:
        html = self._download_webpage(url)
        base = self._book_base(url)
        meta = self._extract_meta(html)
        entries = self._extract_toc(html, url, base)
        if not entries:
            raise LookupError(f"未在目录页发现章节链接: {url}")

        book_id = self._search_regex(r"(\d+)/?$", base, "book_id",
                                     default=meta["title"])
        return {
            "_type": "novel",
            "id": book_id,
            "title": meta["title"] or "未知书名",
            "author": meta["author"],
            "description": meta["description"],
            "cover": meta["cover"],
            "entries": entries,
        }

    def _extract_meta(self, html: str) -> dict:
        """多来源元信息：meta 标签 > <h1> > 正则。"""
        title = self._html_search_meta(self.META_TITLE_KEYS, html, default=None
        ) or self._search_regex(r"<h1[^>]*>([^<]+)</h1>", html, "title", default=None
        ) or self._clean_page_title(html)

        author = self._html_search_meta(self.META_AUTHOR_KEYS, html, default=""
        ) or self._search_regex(
            r"(?:作者|Author)[：:]\s*([^<\s]{1,20})", html, "author", default="")

        description = self._html_search_meta(
            self.META_DESC_KEYS, html, default="")
        cover = self._html_search_meta(
            ["og:image", "twitter:image", "image"], html, default="")
        return {"title": title or "", "author": author or "",
                "description": description or "", "cover": cover or ""}

    # ---- 目录提取（含分页合并） ----

    def _extract_toc(self, html: str, url: str, base: str) -> list[dict]:
        """收集目录页的章节链接，处理多分页目录（合并而非覆盖）。"""
        seen: dict[str, dict] = {}
        pages = self._toc_pages(html, url, base)
        for page_url, page_html in pages:
            for href, text in self._iter_links(page_html):
                abs_url = self.absolute_url(href, page_url)
                if not abs_url.startswith(base):
                    continue
                m = self.CHAPTER_HREF_RE.match(abs_url)
                if not m:
                    continue
                ch_id = m.group(1)
                text = text.strip() or f"第{ch_id}章"
                cur = seen.get(ch_id)
                if cur is None:
                    seen[ch_id] = {
                        "_type": "chapter",
                        "id": ch_id,
                        "title": text,
                        "url": abs_url,
                    }
                elif self.CH_TITLE_RE.match(text) and not self.CH_TITLE_RE.match(cur["title"]):
                    # 同一章节的更优标题（目录里的"第一章 梦"覆盖按钮文字"开始阅读"）
                    cur["title"] = text
        # 按 URL 中数字 id 排序（目录顺序即章节顺序）
        entries = sorted(seen.values(), key=lambda e: int(e["id"]))
        for i, e in enumerate(entries, 1):
            e["index"] = i
        return entries

    def _toc_pages(self, html: str, url: str, base: str) -> list[tuple[str, str]]:
        """主目录页 + 分页目录（list*.html / index_*.html），去重有序。"""
        pages = [(url, html)]
        extra: list[str] = []
        for href, _ in self._iter_links(html):
            abs_url = self.absolute_url(href, url)
            if abs_url.startswith(base) and self.TOC_PAGE_RE.match(abs_url):
                if abs_url != url and abs_url not in extra:
                    extra.append(abs_url)
        for page_url in extra[:20]:  # 防御：分页目录不应超过 20 页
            try:
                pages.append((page_url, self._download_webpage(page_url)))
            except Exception as e:
                log.warning("目录分页抓取失败（跳过）: %s — %s", page_url, e)
        return pages

    @staticmethod
    def _iter_links(html: str):
        for m in re.finditer(
            r"""<a\s[^>]*href\s*=\s*["']?([^"'\s>]+)["']?[^>]*>(.*?)</a>""",
            html, re.IGNORECASE | re.DOTALL,
        ):
            text = re.sub(r"<[^>]+>", "", m.group(2))
            yield m.group(1), text

    @staticmethod
    def _book_base(url: str) -> str:
        """书籍 URL 前缀：https://site/kan/94854/129.html -> https://site/kan/94854/"""
        u = re.sub(r"[^/]+\.html?$", "", url)
        return u if u.endswith("/") else u + "/"

    # ---- 章节页 ----

    def parse_chapter_page(self, html: str, base_url: str, title: str | None = None) -> dict:
        content_div = self._best_content_div(html)
        body = self._div_inner(html, content_div) if content_div else ""

        # 去掉 <p class="readinline"> 广告块与脚本样式
        body = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
        body = re.sub(r'<p[^>]*class="[^"]*readinline[^"]*"[^>]*>.*?</p>', "", body,
                      flags=re.I | re.S)

        text = re.sub(r"<br\s*/?>", "\n", body, flags=re.I)
        text = re.sub(r"</p\s*>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text)
        text = html_mod.unescape(text)  #   & 等实体
        text = text.replace("\xa0", " ")
        text = text.replace("\u3000", "  ")  # 全角空格 -> 缩进

        page_title = title or self._clean_page_title(html)
        next_href = self._next_href(html, base_url)

        return {"title": page_title, "content": text, "next_href": next_href}

    def _clean_page_title(self, html: str) -> str:
        """从页面提取章节标题，剥离站点模板后缀。子类可覆盖标题模板。"""
        h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html)
        if h1:
            return html_mod.unescape(h1.group(1)).strip()
        t = re.search(r"<title>([^<]+)</title>", html)
        if not t:
            return ""
        raw = html_mod.unescape(t.group(1)).strip()
        # 笔趣阁标题模板：书名-章名-站点（bie5） / 章名_书名_分类_站点（bcea）
        if "_" in raw and re.match(r"^第|序章|楔子|后记", raw.split("_")[0].strip()):
            return raw.split("_")[0].strip()
        if "-" in raw:
            parts = [p.strip() for p in raw.split("-") if p.strip()]
            if len(parts) >= 3 and "笔趣阁" in parts[-1]:
                return parts[1]
            if len(parts) >= 2:
                return parts[0] if "笔趣阁" in parts[1] else parts[1]
        return raw

    @staticmethod
    def _next_href(html: str, base_url: str) -> str | None:
        """找"下一章/下一页"链接（同章子分页或下一章）。"""
        from urllib.parse import urljoin
        best = None
        for m in re.finditer(
            r"""<a\s[^>]*href\s*=\s*["']?([^"'\s>]+)["']?[^>]*>(.*?)</a>""",
            html, re.IGNORECASE | re.DOTALL,
        ):
            text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            if re.search(r"下一[章节页]|下页|next", text, re.IGNORECASE):
                best = m.group(1)
                break
        if best is None:
            m = re.search(
                r"""<a[^>]+class="[^"]*next[^"]*"[^>]*href\s*=\s*["']?([^"'\s>]+)""",
                html, re.I)
            if m:
                best = m.group(1)
        return urljoin(base_url, best) if best else None

    @classmethod
    def _best_content_div(cls, html: str):
        """给候选正文容器打分：文本量大、链接少者胜（打分表 = CONTENT_CANDIDATES）。"""
        best, best_score = None, -1.0
        for attr, name in cls.CONTENT_CANDIDATES:
            if attr == "id":
                pat = rf'<div[^>]+id\s*=\s*["\']?{re.escape(name)}["\']?[^>]*>'
            else:
                pat = (rf'<div[^>]+class\s*=\s*["\'][^"\']*\b{re.escape(name)}\b'
                       rf'[^"\']*["\'][^>]*>')
            for m in re.finditer(pat, html, re.IGNORECASE):
                inner = cls._div_inner(html, m)
                plain = re.sub(r"<[^>]+>", "", inner)
                links = sum(len(t) for t in re.findall(r"<a[^>]*>(.*?)</a>", inner, re.S))
                score = len(plain.strip()) - 2 * links
                if score > best_score:
                    best, best_score = m, score
        return best

    @staticmethod
    def _div_inner(html: str, open_match) -> str:
        """从 <div ...> 开始标签匹配到配对的 </div>（处理嵌套）。"""
        start = open_match.end()
        depth = 1
        pos = start
        tag_re = re.compile(r"<(/?)div\b[^>]*>", re.IGNORECASE)
        while depth:
            m = tag_re.search(html, pos)
            if not m:
                return html[start:]
            if m.group(1):  # </div>
                depth -= 1
                if depth == 0:
                    return html[start:m.start()]
            else:
                depth += 1
            pos = m.end()
        return html[start:]
