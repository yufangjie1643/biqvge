# biqudl

参考 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 架构的网络小说下载器。

一条命令把整本小说抓下来，输出 txt / Markdown / 单文件 HTML / EPUB，支持多站点、
浏览器伪装、cookie 登录态、断点续传、无人值守自动追更。

```bash
biqudl https://www.bcea.cc/kan/94854/
# -> output/乱世书.txt
```

## 特性

- **yt-dlp 式架构**：提取器插件（`extractor/`）+ 下载器抽象（http / aria2c）+ 后处理链（txt/md/html/epub）
- **多站点**：通用笔趣阁模板零配置嗅探 + 站点专用提取器；新站只覆盖钩子（见 [docs/writing-extractors.md](docs/writing-extractors.md)）
- **多格式**：`--to txt,md,html,epub` 一次全出，另有 `--write-info-json`
- **浏览器伪装**：`--client chrome/edge/firefox/safari/ios/android` 整套请求头指纹（含 sec-ch-ua 一致性）
- **Cookie**：`--cookies`（Netscape 文件）或 `--cookies-from-browser`（本机 Chrome/Edge/Firefox 直读）
- **健壮下载**：aria2c 批量 + HTTP 双下载器、断点续传、下载存档、缺失校验自动补
- **无人值守**：`--update` 追更 + `-a` 书单 + 配置文件 + 运行报告 + 退出码（见 [docs/unattended.md](docs/unattended.md)）

## 安装

```bash
git clone https://github.com/<you>/biqudl.git
cd biqudl
uv venv
uv pip install --python .venv -e ".[dev]"
```

或 pipx：

```bash
pipx install .
```

依赖：Python ≥ 3.10；[aria2c](https://aria2.github.io/)（可选，检测到则优先使用）。

## 快速开始

```bash
# 整本书（txt）
biqudl https://site/kan/12345/

# 多格式一次全出
biqudl --to txt,md,html,epub --write-info-json https://site/kan/12345/

# 只要前 100 章
biqudl --chapter-range 1-100 https://site/kan/12345/

# 分章输出
biqudl -o "novels/%(title)s/%(chapter_index)04d-%(chapter_title)s.%(ext)s" URL

# 伪装成 iPhone + 本机 Firefox 登录态
biqudl --client ios --cookies-from-browser firefox URL

# 无人值守每日追更
biqudl --update --download-archive books.txt -a watch.txt
```

## 命令行

```
biqudl [OPTIONS] URL [URL...]
```

| 分组 | 选项 |
|---|---|
| 输入 | `-a FILE` 批量 URL、`--config-location FILE` |
| 输出 | `-o TEMPLATE`、`--to txt,md,html,epub`、`--[no-]write-description`、`--write-info-json` |
| 范围 | `--chapter-range 1-100,200-`、`--start-at N`、`--stop-at N` |
| 下载 | `--downloader auto/http/aria2c`、`-N` 并发、`-r` 重试、`--sleep-requests`、`--max-download-limit` |
| 伪装 | `--client`、`--user-agent`、`--proxy`、`--cookies`、`--cookies-from-browser` |
| 自动化 | `--download-archive`、`--update`、`--no-overwrites`、`--write-report`、`--workdir` |
| 调试 | `-q` / `-v` |

输出模板字段：`%(title)s` `%(id)s` `%(author)s` `%(ext)s` `%(chapter_index)04d` `%(chapter_title)s`。
含 `chapter_*` 字段即分章输出。

完整选项见 `biqudl --help`。

## 配置文件

`biqudl.conf`（或 `--config-location`），与命令行选项同名：

```ini
to = txt,md
client = chrome
download-archive = books.txt
update = true

[urls]
https://site/kan/12345/
```

优先级：命令行 > 配置文件 > 默认值。

## 文档

- [docs/writing-extractors.md](docs/writing-extractors.md) —— 提取器开发指南（接入新站）
- [docs/unattended.md](docs/unattended.md) —— 无人值守自动追更（计划任务/cron/巡检）
- [TASKS.md](TASKS.md) —— 设计方案与里程碑记录

## 开发

```bash
.venv\Scripts\python.exe -m pytest tests -q     # 97 个测试
```

测试基于真实站点存档页面（目标站已关站）固化解析行为，另含本地夹具服务器端到端验证。

## 说明

本工具面向个人已购/免费内容的离线阅读，请遵守目标站点的服务条款与版权法规。
