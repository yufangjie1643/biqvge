"""提取器注册表（对应 yt-dlp 的 extractor/__init__.py）。

注册机制（M1 落地）：提取器按注册顺序排列，第一个匹配 _VALID_URL 的胜出，
GenericNovelIE 永远排最后。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Type

if TYPE_CHECKING:
    from .common import NovelInfoExtractor

_EXTRACTOR_CLASSES: list[Type["NovelInfoExtractor"]] = []
_imported = False


def import_extractors() -> None:
    """导入全部提取器模块以触发注册（对应 yt-dlp 的 import_extractors）。"""
    global _imported
    if _imported:
        return
    _imported = True
    from . import generic  # noqa: F401  触发 @register_extractor
    # 站点专用提取器（排在 Generic 前面）
    from . import bceacc  # noqa: F401
    from . import bie5  # noqa: F401


def register_extractor(cls: Type["NovelInfoExtractor"]) -> Type["NovelInfoExtractor"]:
    """类装饰器：注册提取器。Generic 提取器插到末尾。

    注意用 cls.__dict__ 判断 IS_GENERIC：专用提取器继承 GenericNovelIE 时
    getattr 会误继承 IS_GENERIC=True。
    """
    if any(c is cls for c in _EXTRACTOR_CLASSES):
        return cls  # 幂等
    if cls.__dict__.get("IS_GENERIC", False):
        _EXTRACTOR_CLASSES.append(cls)
    else:
        # 插到 Generic 之前
        generic_idx = next(
            (i for i, c in enumerate(_EXTRACTOR_CLASSES)
             if c.__dict__.get("IS_GENERIC", False)),
            len(_EXTRACTOR_CLASSES),
        )
        _EXTRACTOR_CLASSES.insert(generic_idx, cls)
    return cls


def gen_extractor_classes() -> list[Type["NovelInfoExtractor"]]:
    """返回全部提取器类，顺序即匹配优先级。"""
    import_extractors()
    return list(_EXTRACTOR_CLASSES)


def get_extractor_for(url: str) -> Type["NovelInfoExtractor"] | None:
    """返回第一个能处理该 URL 的提取器类。"""
    import_extractors()
    for cls in _EXTRACTOR_CLASSES:
        if cls.suitable(url):
            return cls
    return None
