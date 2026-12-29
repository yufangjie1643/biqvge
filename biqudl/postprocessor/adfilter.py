"""广告行过滤（PostProcessor 链的第一环）。

规则来自真实站点采样（bcea.cc / bie5.cc 全库 200 章统计）：
  - '请收藏：https://m.07br.cc'（bie5，100% 出现）
  - '（温馨提示：请关闭畅读或阅读模式，否则内容无法正常显示）'（bie5）
  - '请收藏本站：https://www.bcea.cc。笔趣阁手机版：https://m.bcea.cc'（bcea）
  - '『点此报错』『加入书签』'（bcea）
  - 'pt39314448。。'（bcea 水印，数字随机）
"""

from __future__ import annotations

import re

__all__ = ["AdFilter", "DEFAULT_AD_PATTERNS"]

DEFAULT_AD_PATTERNS = [
    r"请收藏[：:].*",
    r"请收藏本站.*",
    r"^（?温馨提示[:：].*",
    r"^『点此报错』『加入书签』$",
    r"笔趣阁手机版.*",
    r"^pt\d{5,}。。?$",                      # 水印
    r"^(?:https?://|//|m\.)\S+$",            # 纯链接行
    r"^手机用户请浏览.*",
    r"^天才一秒记住.*",
    r"^记住本站.*",
    r"^最新网址.*",
]


class AdFilter:
    """按正则集合剔除广告行，可追加站点自定义规则。"""

    name = "AdFilter"

    def __init__(self, extra_patterns: list[str] | None = None):
        patterns = list(DEFAULT_AD_PATTERNS) + list(extra_patterns or [])
        self._res = [re.compile(p) for p in patterns]

    def is_ad(self, line: str) -> bool:
        s = line.strip()
        return bool(s) and any(r.search(s) for r in self._res)

    def run(self, text: str) -> str:
        """过滤整章文本，同时压掉多余空行。"""
        kept = [l for l in text.splitlines() if not self.is_ad(l)]
        # 压缩连续空行为一个
        out: list[str] = []
        for line in kept:
            if line.strip() == "" and out and out[-1].strip() == "":
                continue
            out.append(line)
        return "\n".join(out).strip()
