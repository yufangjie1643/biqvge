"""bcea.cc 专用提取器（笔趣阁模板变体）。

真实结构（据 951 章存档定型）：
  - URL:   https://www.bcea.cc/kan/<book_id>/  章节 /kan/<id>/N.html
  - 标题:  章名_书名_分类_笔趣阁（如 '第八百二十六章 神魂分离_乱世书_女生_笔趣阁'）
  - 元信息: og:novel:book_name / og:novel:author / og:description（齐备）
  - 目录:   <div class="listmain"> 含 <span class="dd_hide"> 折叠区
  - 正文:   #chaptercontent.Readarea.ReadAjax_content（无子分页）
  - 广告:   '请收藏本站：…笔趣阁手机版：…'、'『点此报错』『加入书签』'、pt+数字 水印
"""

from __future__ import annotations

import html as html_mod
import re

from . import register_extractor
from .generic import GenericNovelIE


@register_extractor
class BceaCcIE(GenericNovelIE):
    IE_NAME = "bceacc"
    _VALID_URL = r"^https?://(?:www\.)?bcea\.cc/kan/\d+"

    # 章节标题模板：章名_书名_分类_站点
    def _clean_page_title(self, html: str) -> str:
        h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html)
        if h1:
            return html_mod.unescape(h1.group(1)).strip()
        t = re.search(r"<title>([^<]+)</title>", html)
        if not t:
            return ""
        raw = html_mod.unescape(t.group(1)).strip()
        return raw.split("_")[0].strip()

    # 正文容器：bcea 只用 #chaptercontent（打分表收敛，避免误吞推荐块）
    CONTENT_CANDIDATES = [
        ("id", "chaptercontent"),
        ("class", "Readarea"),
    ]
