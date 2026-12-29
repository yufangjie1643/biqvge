"""bie5.cc 专用提取器（笔趣阁模板变体，带章节子分页）。

真实结构（据 2054 章存档定型）：
  - URL:   https://<mirror>.bie5.cc/html/<book_id>/  章节 /html/<id>/N.html
  - 标题:  书名-章名-站点（如 '十方乾坤-第九章 因果-笔趣阁'）
  - 元信息: og:novel:book_name / og:novel:author
  - 正文:   #chaptercontent.Readarea.ReadAjax_content
  - 子分页: 长章节拆为 N.html / N_2.html / N_3.html…（旧工具在此截断——已由
            core 的链式跟随修复）
  - 广告:   '请收藏：https://m.07br.cc'、'（温馨提示：请关闭畅读或阅读模式…）'
"""

from __future__ import annotations

import html as html_mod
import re

from . import register_extractor
from .generic import GenericNovelIE


@register_extractor
class Bie5IE(GenericNovelIE):
    IE_NAME = "bie5"
    # 镜像子域多变（0a6ca3388eefac0c.bie5.cc 等），只锚定 bie5.cc + /html/<id>/
    _VALID_URL = r"^https?://[^/]*bie5\.cc/html/\d+"

    # 章节标题模板：书名-章名-站点
    def _clean_page_title(self, html: str) -> str:
        h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html)
        if h1:
            return html_mod.unescape(h1.group(1)).strip()
        t = re.search(r"<title>([^<]+)</title>", html)
        if not t:
            return ""
        raw = html_mod.unescape(t.group(1)).strip()
        parts = [p.strip() for p in raw.split("-") if p.strip()]
        if len(parts) >= 3 and "笔趣阁" in parts[-1]:
            return parts[1]
        return raw

    CONTENT_CANDIDATES = [
        ("id", "chaptercontent"),
        ("class", "Readarea"),
    ]
