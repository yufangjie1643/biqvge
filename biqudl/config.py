"""配置文件支持（M6：6.2）。

配置文件语法（biqudl.conf）：
  # 注释
  to = txt,md
  output = output/%(title)s.%(ext)s
  client = chrome
  downloader = aria2c
  download-archive = books.txt

  [urls]              # 可选：追加 URL（配合 6.6 书单订阅）
  https://site/kan/12345/

优先级：命令行 > 配置文件 > 内置默认。
配置项名与命令行选项同名（去前导 --，- 换 _ 作键的两种写法均可）。
"""

from __future__ import annotations

import logging
from pathlib import Path

__all__ = ["load_config", "merge_params", "DEFAULT_CONFIG_NAME"]

log = logging.getLogger("biqudl.config")

DEFAULT_CONFIG_NAME = "biqudl.conf"

# 选项类型：str / int / float / bool / list（逗号分隔）
_OPTION_TYPES: dict[str, str] = {
    "batch_file": "str", "config_location": "str",
    "output": "str", "to": "list", "write_description": "bool",
    "write_info_json": "bool",
    "chapter_range": "str", "start_at": "int", "stop_at": "int",
    "downloader": "str", "concurrent_fragments": "int", "retries": "int",
    "sleep_requests": "float", "max_download_limit": "str",
    "client": "str", "user_agent": "str", "proxy": "str",
    "cookies": "str", "cookies_from_browser": "str",
    "download_archive": "str", "update": "bool", "no_overwrites": "bool",
    "workdir": "str", "write_report": "str",
    "quiet": "bool", "verbose": "bool",
}


def load_config(path: str | Path) -> dict:
    """解析配置文件，返回 {选项名: 值}。[urls] 段收集到 'urls' 列表。"""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")
    result: dict = {"urls": []}
    section = ""
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if section == "urls":
            result["urls"].append(line)
            continue
        if "=" not in line:
            log.warning("%s:%d 无法解析（跳过）: %s", path.name, lineno, line)
            continue
        key, _, value = line.partition("=")
        key = key.strip().lstrip("-").replace("-", "_")
        value = value.strip()
        typ = _OPTION_TYPES.get(key)
        if typ is None:
            log.warning("%s:%d 未知配置项（跳过）: %s", path.name, lineno, key)
            continue
        try:
            result[key] = _coerce(value, typ)
        except ValueError as e:
            log.warning("%s:%d 配置项 %s 值无效（跳过）: %s", path.name, lineno, key, e)
    log.debug("加载配置 %s: %d 项", path.name, len(result) - 1)
    return result


def _coerce(value: str, typ: str):
    if typ == "bool":
        return value.lower() in ("1", "true", "yes", "on")
    if typ == "int":
        return int(value)
    if typ == "float":
        return float(value)
    if typ == "list":
        return [v.strip() for v in value.split(",") if v.strip()]
    return value


def merge_params(cli_params: dict, config: dict, cli_defaults: dict) -> dict:
    """合并参数：命令行显式指定 > 配置文件 > 默认值。

    cli_params: vars(args)；cli_defaults: build_parser 各选项的默认值表。
    显式指定与否通过与默认值比较判断（argparse 无 --unset 语义的折中）。
    """
    merged = dict(config)
    for key, value in cli_params.items():
        if key in ("urls", "config_location"):
            continue
        if key in config and value == cli_defaults.get(key):
            continue  # 命令行未显式指定，保留配置文件值
        merged[key] = value
    # 命令行 URL 优先，配置文件 [urls] 追加
    merged["urls"] = list(cli_params.get("urls") or []) + list(config.get("urls") or [])
    return merged
