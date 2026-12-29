"""提取器基类（对应 yt-dlp 的 extractor/common.py 的 InfoExtractor）。

提取器只负责把页面解析成"信息字典"，不写文件、不下载：
  - 一本书: {'_type': 'novel', 'id', 'title', 'author', 'description', 'entries': [...]}
  - 一章:   {'_type': 'chapter', 'id', 'index', 'title', 'url'}

站点提取器继承 NovelInfoExtractor，声明 _VALID_URL，实现 real_extract()。
"""

from __future__ import annotations

import re
from typing import Callable
from urllib.parse import urljoin

from ..network import fetch_page

__all__ = ["NovelInfoExtractor", "NO_DEFAULT"]

NO_DEFAULT = object()


class NovelInfoExtractor:
    """所有站点提取器的基类。"""

    IE_NAME: str = "biquge"          # 提取器名，日志与 info['extractor'] 用
    _VALID_URL: str = r"^$"          # 能处理的书籍页 URL 正则
    IS_GENERIC: bool = False         # Generic 兜底提取器置 True，注册时永远排最后

    def __init__(self, fetcher: Callable[[str], str] | None = None):
        # 注入 fetcher 便于测试（fixture 服务器 / 本地文件）
        self._fetch = fetcher or fetch_page

    @classmethod
    def suitable(cls, url: str) -> bool:
        return re.match(cls._VALID_URL, url) is not None

    # ---- 对外入口 ----

    def extract(self, url: str) -> dict:
        """提取书籍信息字典。子类实现 real_extract。"""
        info = self.real_extract(url)
        info.setdefault("extractor", self.IE_NAME)
        info.setdefault("webpage_url", url)
        return info

    def real_extract(self, url: str) -> dict:
        raise NotImplementedError(f"{type(self).__name__} 未实现 real_extract")

    # ---- 章节页解析（下载流水线会调用） ----

    def parse_chapter_page(self, html: str, base_url: str) -> dict:
        """解析章节页，返回 {'title', 'content', 'next_href'}。

        next_href: 同章子分页或下一章的 href（已解析为绝对 URL），没有则 None。
        子类按站点结构覆盖；默认实现按通用笔趣阁模板。
        """
        raise NotImplementedError(f"{type(self).__name__} 未实现 parse_chapter_page")

    # ---- 通用辅助方法（对应 InfoExtractor 的同名设计） ----

    def _download_webpage(self, url: str) -> str:
        return self._fetch(url)

    def _search_regex(
        self,
        pattern: str,
        string: str,
        name: str,
        default: object = NO_DEFAULT,
        flags: int = 0,
    ) -> str | None:
        """在字符串中搜索正则分组，失败时按 default 处理。"""
        m = re.search(pattern, string, flags)
        if m:
            return next((g for g in m.groups() if g is not None), m.group(0))
        if default is not NO_DEFAULT:
            return default  # type: ignore[return-value]
        raise LookupError(f"无法提取 {name}（模式: {pattern!r}）")

    def _html_search_meta(
        self,
        keys: str | list[str],
        html: str,
        default: object = NO_DEFAULT,
        name: str = "meta",
    ) -> str | None:
        """按 property/name 提取 <meta> 的 content，keys 可为多个候选名。"""
        if isinstance(keys, str):
            keys = [keys]
        for key in keys:
            m = re.search(
                rf'<meta[^>]+(?:property|name)\s*=\s*["\']{re.escape(key)}["\'][^>]*>',
                html, re.IGNORECASE,
            )
            if not m:
                continue
            tag = m.group(0)
            c = re.search(r'content\s*=\s*["\']([^"\']*)["\']', tag)
            if c and c.group(1).strip():
                return c.group(1).strip()
        if default is not NO_DEFAULT:
            return default  # type: ignore[return-value]
        raise LookupError(f"无法提取 meta: {keys}")

    @staticmethod
    def absolute_url(href: str, base_url: str) -> str:
        return urljoin(base_url, href)
