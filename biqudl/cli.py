"""命令行入口（对应 yt-dlp 的 options.py + __init__.py 的 main）。

M0 阶段：只负责解析参数并构造 BiqugeDL，各功能在后续里程碑接线。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import BiqugeDL
from .utils import setup_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="biqudl",
        description="参考 yt-dlp 架构的网络小说下载器",
    )
    parser.add_argument("--version", action="version", version=f"biqudl {__version__}")

    # ---- 输入 ----
    g_in = parser.add_argument_group("输入")
    g_in.add_argument("urls", nargs="*", metavar="URL",
                      help="书籍目录页 URL（可多个）")
    g_in.add_argument("-a", "--batch-file", metavar="FILE",
                      help="批量 URL 文件，每行一个，支持 # 注释")
    g_in.add_argument("--config-location", metavar="FILE",
                      help="配置文件路径（默认读取 ./biqudl.conf）")

    # ---- 输出 ----
    g_out = parser.add_argument_group("输出")
    g_out.add_argument("-o", "--output", metavar="TEMPLATE",
                       default="output/%(title)s.%(ext)s",
                       help="输出模板（默认: %(default)s）")
    g_out.add_argument("--to", metavar="FMT[,FMT...]", default="txt",
                       help="输出格式，可多选：txt,md,html,epub（默认: %(default)s）")
    g_out.add_argument("--write-description",
                       action=argparse.BooleanOptionalAction, default=True,
                       help="输出中包含书籍简介（默认包含，--no-description 关闭）")
    g_out.add_argument("--write-info-json", action="store_true",
                       help="额外导出 <书名>.info.json")

    # ---- 范围 ----
    g_range = parser.add_argument_group("章节范围")
    g_range.add_argument("--chapter-range", metavar="RANGES",
                         help="章节范围表达式，如 1-100,200-")
    g_range.add_argument("--start-at", metavar="N", type=int,
                         help="从第 N 章开始（1 起）")
    g_range.add_argument("--stop-at", metavar="N", type=int,
                         help="下载到第 N 章为止")

    # ---- 下载 ----
    g_dl = parser.add_argument_group("下载")
    g_dl.add_argument("--downloader", choices=["auto", "http", "aria2c"],
                      default="auto",
                      help="下载器（默认: %(default)s，auto=优先 aria2c）")
    g_dl.add_argument("-N", "--concurrent-fragments", metavar="N", type=int,
                      default=12, help="并发下载数（默认: %(default)s）")
    g_dl.add_argument("-r", "--retries", metavar="N", type=int, default=3,
                      help="失败重试次数（默认: %(default)s）")
    g_dl.add_argument("--sleep-requests", metavar="SECONDS", type=float,
                      default=0.0, help="每次请求间隔秒数")
    g_dl.add_argument("--max-download-limit", metavar="RATE",
                      help="限速，如 500K / 2M")

    # ---- 伪装与身份 ----
    g_id = parser.add_argument_group("伪装与身份")
    g_id.add_argument("--client", metavar="NAME",
                      default="chrome",
                      help="浏览器伪装 profile：chrome,edge,firefox,safari,ios,android（默认: %(default)s）")
    g_id.add_argument("--user-agent", metavar="UA",
                      help="自定义 User-Agent（覆盖 --client）")
    g_id.add_argument("--proxy", metavar="URL",
                      help="代理，如 http://127.0.0.1:7890")
    g_id.add_argument("--cookies", metavar="FILE",
                      help="Netscape 格式 cookie 文件")
    g_id.add_argument("--cookies-from-browser", metavar="BROWSER",
                      help="从本机浏览器读取 cookie：chrome,edge,brave,firefox,...")

    # ---- 自动化 ----
    g_auto = parser.add_argument_group("自动化")
    g_auto.add_argument("--download-archive", metavar="FILE",
                        help="下载存档文件，已下载章节自动跳过")
    g_auto.add_argument("--update", action="store_true",
                        help="只下载目录新增章节（配合 --download-archive）")
    g_auto.add_argument("--no-overwrites", action="store_true",
                        help="已存在的输出文件不覆盖")
    g_auto.add_argument("--write-report", metavar="FILE",
                        help="运行报告输出路径（json，供无人值守巡检）")
    g_auto.add_argument("--workdir", metavar="DIR", default="cache",
                        help="章节缓存目录（默认: %(default)s）")

    # ---- 调试 ----
    g_dbg = parser.add_argument_group("调试")
    g_dbg.add_argument("-q", "--quiet", action="store_true", help="安静模式")
    g_dbg.add_argument("-v", "--verbose", action="store_true", help="详细日志")

    return parser


def parse_output_formats(value) -> list[str]:
    if isinstance(value, list):
        fmts = [str(f).strip().lower() for f in value if str(f).strip()]
    else:
        fmts = [f.strip().lower() for f in str(value).split(",") if f.strip()]
    allowed = {"txt", "md", "html", "epub", "json"}
    unknown = [f for f in fmts if f not in allowed]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"不支持的输出格式: {', '.join(unknown)}（可选: {', '.join(sorted(allowed))}）")
    return fmts or ["txt"]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        args.to = parse_output_formats(args.to)
    except argparse.ArgumentTypeError as e:
        parser.error(str(e))

    # 6.2 配置文件：显式 --config-location 或默认 ./biqudl.conf（存在才读）
    from .config import DEFAULT_CONFIG_NAME, load_config, merge_params
    config_path = args.config_location or DEFAULT_CONFIG_NAME
    config: dict = {}
    if Path(config_path).exists():
        try:
            config = load_config(config_path)
            if not args.config_location:
                logging.getLogger("biqudl.config").info(
                    "已加载默认配置: %s", config_path)
        except OSError as e:
            parser.error(f"无法读取配置文件: {e}")
    elif args.config_location:
        parser.error(f"配置文件不存在: {config_path}")

    cli_defaults = {a.dest: a.default for a in parser._actions}
    cli_defaults["to"] = parse_output_formats(cli_defaults.get("to") or ["txt"])
    params = merge_params(vars(args), config, cli_defaults)
    try:
        params["to"] = parse_output_formats(params.get("to") or ["txt"])
    except argparse.ArgumentTypeError as e:
        parser.error(str(e))

    setup_logging(quiet=params.get("quiet"),
                  verbosity=1 if params.get("verbose") else 0)

    # 6.1 批量文件：支持 # 注释与空行
    urls = list(params["urls"])
    if params.get("batch_file"):
        try:
            with open(params["batch_file"], encoding="utf-8") as f:
                urls.extend(
                    line.strip() for line in f
                    if line.strip() and not line.strip().startswith("#")
                )
        except OSError as e:
            parser.error(f"无法读取批量文件: {e}")

    if not urls:
        parser.error("请至少提供一个 URL（命令行 / -a 批量文件 / 配置文件 [urls] 段）")

    ydl = BiqugeDL(params)
    return ydl.run(urls)


if __name__ == "__main__":
    sys.exit(main())
