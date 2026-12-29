"""通用工具：日志、文件名清洗、编码检测。"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

import chardet

__all__ = [
    "setup_logging",
    "get_logger",
    "sanitize_filename",
    "detect_encoding",
    "read_text_auto",
]

# Windows 文件名非法字符与保留名
_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def setup_logging(verbosity: int = 0, quiet: bool = False) -> None:
    """配置全局日志。verbosity: -1=quiet, 0=info, 1+=debug。"""
    if quiet:
        level = logging.ERROR
    elif verbosity >= 1:
        level = logging.DEBUG
    else:
        level = logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)s [%(name)s] %(message)s",
        stream=sys.stderr,
        force=True,
    )


def get_logger(name: str = "biqudl") -> logging.Logger:
    return logging.getLogger(name)


def sanitize_filename(name: str, max_length: int = 150) -> str:
    """清洗为跨平台安全的文件名（保留中文与常用字符）。"""
    name = _ILLEGAL_CHARS.sub("_", name).strip(" .")
    # 去掉控制字符与连续空白
    name = re.sub(r"\s+", " ", name)
    stem = name.split(".")[0].upper()
    if stem in _RESERVED_NAMES:
        name = f"_{name}"
    if not name:
        name = "untitled"
    if len(name) > max_length:
        name = name[:max_length].rstrip(" .") or "untitled"
    return name


def detect_encoding(raw: bytes) -> str:
    """检测字节串编码。优先级（4.5）：

    1. BOM
    2. HTML meta charset（站点声明最可信，优先于 chardet）
    3. chardet 猜测（置信度 >= 0.5）
    4. 逐个试探 utf-8 / gbk / big5 / utf-16
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith(b"\xff\xfe"):
        return "utf-16"
    if raw.startswith(b"\xfe\xff"):
        return "utf-16"

    candidates = []

    # meta charset：<meta charset="gbk"> / <meta http-equiv="Content-Type" content="... charset=gbk">
    head = raw[:4096]
    m = re.search(rb"""<meta[^>]+charset\s*=\s*["']?\s*([\w-]+)""", head, re.IGNORECASE)
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))

    guess = chardet.detect(raw)
    encoding = (guess.get("encoding") or "").lower()
    confidence = guess.get("confidence") or 0
    if encoding and confidence >= 0.5:
        candidates.append(encoding)

    # chardet 常见别名归一 + 兜底试探顺序
    alias = {"gb2312": "gbk", "gb18030": "gbk", "ascii": "utf-8",
             "gbk": "gbk", "big5": "big5", "utf8": "utf-8"}
    candidates += ["utf-8", "gbk", "big5", "utf-16"]
    seen = set()
    for enc in candidates:
        enc = alias.get(enc.lower(), enc)
        if enc in seen:
            continue
        seen.add(enc)
        try:
            raw.decode(enc)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return "utf-8"


def read_text_auto(path: str | Path, encoding: str | None = None) -> str:
    """读取文本文件，未指定编码时自动检测。"""
    raw = Path(path).read_bytes()
    enc = encoding or detect_encoding(raw)
    return raw.decode(enc, errors="replace")
