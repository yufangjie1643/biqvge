# Changelog

## 0.1.0 — 2026-12-30

首个版本。参考 yt-dlp 架构的网络小说下载器。

### 架构

- 提取器插件体系：`NovelInfoExtractor` 基类 + 注册表（先匹配先生效，Generic 垫底）
- 下载器抽象：HTTP / aria2c 双实现，`--downloader auto/http/aria2c`
- 后处理链：`PostProcessor` 基类，`--to txt,md,html,epub` 多格式并行

### 功能

- 通用笔趣阁模板零配置嗅探（og:novel meta、正文容器打分、目录发现、分页合并）
- 站点专用提取器：bcea.cc、bie5.cc（含镜像子域），新站只覆盖钩子
- 章节子分页链式跟随合并（修复旧工具每章只抓一页的截断缺陷）
- 输出格式：txt、Markdown（YAML front-matter）、单文件 HTML（目录跳转/深色模式）、
  EPUB（含封面）、info-json
- 输出模板：整本/分章双模式，`%(title)s` 等 6 个字段
- 浏览器伪装：chrome/edge/firefox/safari/ios/android 六套整套请求头指纹
  （sec-ch-ua 与 UA 自我一致），移动站自动切换
- Cookie：Netscape 文件 / 浏览器直读（Windows DPAPI 解密、Firefox WAL 合并）
- 反爬：403/429/503 退避重试（尊重 Retry-After、随机抖动）、限速、请求间隔
- 健壮下载：断点续传、下载存档、缺失校验自动补、幂等重跑
- 无人值守：`--update` 追更、`-a` 书单、配置文件（biqudl.conf）、运行报告 json、
  退出码规范化
- 广告过滤：真实站点采样的广告/水印模式，规则可配置

### 已知限制

- Chrome 127+ v20 app-bound cookie 需扩展导出（报错含指引）
- JS 渲染（`--render js`）与 YAML 站点配置未实现（见 TASKS.md P2）
- PDF 输出不做（HTML 可打印为 PDF）
