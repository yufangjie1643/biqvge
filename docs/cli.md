# CLI 全选项参考

`biqudl [OPTIONS] URL [URL...]`。本文是 `--help` 的展开版，含取值语义与示例。

## 输入

| 选项 | 说明 |
|---|---|
| `URL...` | 书籍目录页 URL，可多个 |
| `-a, --batch-file FILE` | 批量文件，每行一个 URL；支持 `#` 注释与空行 |
| `--config-location FILE` | 配置文件路径；不指定则读取 `./biqudl.conf`（存在才读） |

## 输出

| 选项 | 说明 |
|---|---|
| `-o, --output TEMPLATE` | 输出模板，默认 `output/%(title)s.%(ext)s` |
| `--to FMT[,FMT...]` | 输出格式多选：`txt,md,html,epub`（`json` = info-json） |
| `--write-description` / `--no-write-description` | 输出含书名简介（默认含） |
| `--write-info-json` | 额外导出 `<书名>.info.json`（元数据 + 章条目，不含正文） |

模板字段：

| 字段 | 含义 |
|---|---|
| `%(title)s` | 书名 |
| `%(id)s` | 书 ID |
| `%(author)s` | 作者 |
| `%(ext)s` | 当前格式扩展名 |
| `%(chapter_index)04d` | 章节序号（4 位补零） |
| `%(chapter_title)s` | 章节标题 |

模板含 `chapter_*` 字段即**分章输出**（每章一个文件，省略书头）。
`epub` 是整本格式，与分章模板互斥。

示例：

```bash
biqudl -o "novels/%(title)s.%(ext)s" URL                    # 整本
biqudl -o "novels/%(title)s/%(chapter_index)04d-%(chapter_title)s.%(ext)s" URL
```

## 章节范围

| 选项 | 说明 |
|---|---|
| `--chapter-range RANGES` | 范围表达式：`1-100,200-`、`5`（单章）、`-10`（前 10 章） |
| `--start-at N` | 从第 N 章开始（1 起） |
| `--stop-at N` | 到第 N 章为止 |

## 下载

| 选项 | 说明 |
|---|---|
| `--downloader auto/http/aria2c` | `auto` = 检测到 aria2c 用 aria2c，否则 http |
| `-N, --concurrent-fragments N` | 并发数（默认 12） |
| `-r, --retries N` | 失败重试次数（默认 3，指数退避） |
| `--sleep-requests SECONDS` | 请求间隔（带随机抖动，礼貌抓取） |
| `--max-download-limit RATE` | 限速，如 `500K` / `2M` |
| `--workdir DIR` | 章节缓存目录（默认 `cache`） |

## 伪装与身份

详见 [cookies-and-disguise.md](cookies-and-disguise.md)。

| 选项 | 说明 |
|---|---|
| `--client chrome/edge/firefox/safari/ios/android` | 浏览器伪装 profile（整套请求头指纹） |
| `--user-agent UA` | 自定义 UA（覆盖 profile） |
| `--proxy URL` | 代理，如 `http://127.0.0.1:7890` |
| `--cookies FILE` | Netscape 格式 cookie 文件 |
| `--cookies-from-browser BROWSER[:PROFILE]` | 本机浏览器直读：chrome/edge/brave/vivaldi/chromium/firefox |

## 自动化

| 选项 | 说明 |
|---|---|
| `--download-archive FILE` | 下载存档：已完成章节自动跳过；删除存档即强制全量重下 |
| `--update` | 只抓目录新增章节并追加到已有 txt/md（配合存档） |
| `--no-overwrites` | 已存在的输出不覆盖 |
| `--write-report FILE` | 运行报告 json（每书成功/失败/新章数/缺失） |
| `--workdir DIR` | 缓存目录（建议用绝对路径或与运行目录绑定） |

## 调试

| 选项 | 说明 |
|---|---|
| `-q, --quiet` | 只输出错误 |
| `-v, --verbose` | 调试日志（含请求头 dump，cookie 值自动打码） |

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部成功（含"无更新"） |
| 1 | 部分失败 |
| 2 | 全部失败 |
