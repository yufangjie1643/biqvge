# 无人值守自动追更

配合 `--update --download-archive` 可挂计划任务全自动追更多本书。
本文给出可直接复制的配置。

## 核心机制

```bash
biqudl --update --download-archive books.txt -a watch.txt
```

- `watch.txt`：书单，每行一个书籍目录页 URL（支持 `#` 注释）
- `books.txt`：下载存档，记录已完成章节；重跑自动跳过
- `--update`：只抓目录新增章节，追加到已有 txt（不重复下载旧章）
- `--write-report report.json`：每次运行写报告（成功/失败/新章数），供巡检

**幂等性保证**：每天跑一次是安全的——无更新时全部跳过（实测退出码 0）。

## 配置文件（biqudl.conf）

不用每次敲全参数。放在运行目录或用 `--config-location` 指定：

```ini
# biqudl.conf —— 与命令行选项同名（- 换 _ 均可）
to = txt,md
output = novels/%(title)s.%(ext)s
client = chrome
downloader = aria2c
download-archive = novels/books.txt
update = true
write-report = novels/report.json
workdir = novels/cache

[urls]                       # 可选：书单直接写进配置
https://site/kan/12345/
https://site/kan/67890/
```

优先级：命令行 > 配置文件 > 默认值。

## Windows 计划任务（每天 6:00 追更）

`update.cmd`：

```bat
@echo off
cd /d D:\Code\biqvge
.venv\Scripts\python.exe -m biqudl --config-location biqudl.conf -a watch.txt
```

注册任务（管理员 PowerShell）：

```powershell
schtasks /create /tn "biqudl-update" /tr "D:\Code\biqvge\update.cmd" /sc daily /st 06:00
```

## Linux / macOS cron（每天 6:00 追更）

```cron
0 6 * * * cd /path/to/biquge && .venv/bin/python -m biqudl --config-location biqudl.conf -a watch.txt >> novels/update.log 2>&1
```

## 巡检：读运行报告

报告（`--write-report`）是 json，每本书一条：

```json
{
  "finished_at": "2026-12-30T06:00:12+00:00",
  "books_total": 2, "books_ok": 2, "books_failed": 0,
  "results": [
    {"url": "...", "title": "乱世书", "ok": true,
     "chapters_total": 951, "chapters_new": 2,
     "outputs": ["novels/乱世书.txt"], "missing": [], "error": null}
  ]
}
```

**退出码**（可直接用于脚本告警）：

| 退出码 | 含义 |
|---|---|
| 0 | 全部成功（含"无更新"） |
| 1 | 部分失败 |
| 2 | 全部失败 |

告警示例（PowerShell）：

```powershell
python -m biqudl --config-location biqudl.conf -a watch.txt
if ($LASTEXITCODE -ne 0) { Send-MailMessage ... }   # 或接任意通知渠道
```

## 常见问题

| 现象 | 处理 |
|---|---|
| 某本书持续失败 | 看 `report.json` 的 `error`；多半站点改版，需更新提取器 |
| 缺章 | 报告 `missing` 列表非空；重跑一次会自动补下 |
| 站点 403 | 配置 `client` 换伪装 profile，或 `cookies-from-browser` 带登录态 |
| 想全量重下 | 删 `books.txt` 存档（缓存保留）即强制重下 |
