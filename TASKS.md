# biqudl 任务清单

> 参考 yt-dlp 架构的网络小说下载器 · 按里程碑渐进实现
> 状态标记：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成
> 每个任务标注：**优先级**（P0 必须 / P1 重要 / P2 锦上添花）、依赖、完成标准（DoD）

---

## M0 · 项目骨架（一切的地基）

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 0.1 | [x] 建立包结构 `biqudl/`（extractor / downloader / postprocessor / utils），`pyproject.toml` 声明依赖与入口 `biqudl = biqudl.cli:main` | P0 | — | `python -m biqudl --help` 出帮助；`pip install -e .` 可装 |
| 0.2 | [x] `cli.py`：argparse 骨架，选项分组（输入/输出/范围/下载/伪装/自动化/调试），先只接线不实现 | P0 | 0.1 | `--help` 显示全部选项分组（对应 yt-dlp options.py 风格） |
| 0.3 | [x] `utils.py`：日志（`-q/-v` 分级）、`sanitize_filename`、`chardet` 编码检测封装 | P0 | 0.1 | 单测通过：非法文件名清洗、gbk/utf-8/big5 检测 |
| 0.4 | [x] `core.py`：`BiqugeDL` 类骨架，`params` 字典 + 流水线空壳 `extract → filter → download → postprocess → archive` | P0 | 0.1 | 空流水线可跑通并打印各阶段日志 |

**里程碑验收**：命令行能解析参数并进入流水线骨架。

---

## M1 · 核心流水线（能下一本书）

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 1.1 | [x] `extractor/common.py`：`NovelInfoExtractor` 基类——`_VALID_URL`/`suitable()`、`_download_webpage`、`_search_regex`、`_html_search_meta`、信息字典约定（`_type: novel/chapter`） | P0 | 0.4 | 基类可派生；信息字典有文档 |
| 1.2 | [x] `extractor/__init__.py`：提取器注册表 `gen_extractor_classes()`（先匹配先生效，Generic 永远最后），对应 yt-dlp 的注册机制 | P0 | 1.1 | 新提取器放入目录即自动注册，无需改核心代码 |
| 1.3 | [x] `extractor/generic.py`：`GenericNovelIE`——嗅探 `og:novel:*` meta、候选正文容器打分（`.Readarea`/`#content`/`#chaptercontent`/`.content`）、目录发现 | P0 | 1.1 | bcea.cc 目录页能抽出书名/简介/全部章节 URL（实测 951 章全中） |
| 1.4 | [x] 目录分页处理：`list` 分页链接**合并**（修复旧代码互相覆盖的 bug），章节去重 + 保持顺序；重复 ID 时优先章节标题（修"开始阅读"按钮抢名 bug） | P0 | 1.3 | 多分页目录合并后章节连续无重复（单测 22 全绿） |
| 1.5 | [x] `downloader/common.py` + `downloader/http.py`：requests 下载器，确定性文件名（按书 ID + 章节 ID，抛弃时间戳目录）+ **子分页链式跟随**（修复旧工具每章只抓一页的截断 bug） | P0 | 0.4 | 章节文件落在 `cache/<book_id>/<chapter_id>.html`，可幂等重跑（实测缓存命中生效） |
| 1.6 | [x] `postprocessor/adfilter.py` + `merge.py`：广告行过滤（3 种真实站点广告 + 水印 pt\d+，规则可配置）→ 合并为整本 txt | P0 | 1.5 | 输出 `output/<书名>.txt`，含标题/简介/分章，广告残留实测 0 |
| 1.7 | [x] 输出模板 `-o`：`%(title)s`/`%(id)s`/`%(author)s`/`%(chapter_index)04d`/`%(chapter_title)s`，含分章输出模式 | P1 | 1.6 | 实测 `output/%(title)s/%(chapter_index)04d-%(chapter_title)s.txt` 分章输出正确 |
| 1.8 | [x] 章节范围过滤 `--chapter-range 1-100,200-` / `--start-at` / `--stop-at` | P1 | 1.1 | 实测 951 -> 3 章过滤正确 |
| 1.9 | [x] 错误处理与重试：指数退避（network.Fetcher），单章失败不中断整本，末尾汇总缺失清单 | P0 | 1.5 | 单测覆盖范围解析；缺失章节 WARNING + 跳过 |

**里程碑验收**：`biqudl https://www.bcea.cc/kan/94854/` 一条命令下完一本书（HTTP 下载器）。旧脚本 `testaria2.py` 可退役对照。

---

## M2 · 下载健壮性（aria2c + 断点续传）

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 2.1 | [x] `downloader/external.py`：`Aria2cDownloader`（对照 yt-dlp `Aria2cFD._make_cmd`）——`--allow-overwrite=true --auto-file-renaming=false`、逐文件 `out=`、查退出码，**替换"3 秒没新文件就 break"** | P0 | 1.5 | 实测幂等：重跑 0 鬼文件、异常退出有日志 |
| 2.2 | [x] `get_suitable_downloader()`：`--downloader {auto,http,aria2c}`，auto=有 aria2c 用 aria2c | P0 | 2.1 | 实测同一本书两路输出一致 |
| 2.3 | [x] 下载存档 `--download-archive FILE`：记录 `biqudl <book_id> <chapter_id>`，重跑跳过已下载 | P0 | 1.5 | 实测：二次运行 0 重复下载；删存档则全量重下（含缓存仍在的强制重下） |
| 2.4 | [x] `--update` 模式：只抓目录新增章节（存档 + 目录 diff），追加到已有输出 | P1 | 2.3 | 实测 2 新/5 总，只下新章并无缝追加 |
| 2.5 | [x] 并发与限速：`-N/--concurrent-fragments`、`--sleep-requests`（分波暂停）、`--max-download-limit`（aria2c/http 双路接线） | P1 | 2.1 | 参数单测覆盖（500K 解析与命令行注入） |
| 2.6 | [x] 缺失文件校验与补下：存在 + 非空 + 像 HTML 三重校验，失败外层重试 + 最终汇总 | P0 | 2.1 | 实测故意删缓存自动补齐 |

**里程碑验收**：批量章节在弱网/断点情况下稳定完成，重复运行零浪费。

---

## M3 · 网络伪装与身份（cookie / 浏览器伪装 / 客户端伪装）

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 3.1 | [x] `network.py`：统一 Session 层——UA、`Referer`、`Accept-Language`、`Accept-Encoding`（有 brotli 解码器才声明 br）、超时、代理 `--proxy` | P0 | 0.4 | 所有请求经过 Fetcher；`-v` dump 请求头（cookie 值打码） |
| 3.2 | [x] 浏览器伪装 profiles：`--client {chrome,edge,firefox,safari,ios,android}` 整套请求头指纹（含 `sec-ch-ua` 系列、UA 指纹一致性） | P0 | 3.1 | 实测 /headers 回显：5 套指纹成套且一致，sec-ch-ua 版本 == UA 版本 |
| 3.3 | [x] 移动站自动切换：`m.`/`wap.`/`mobile.` 域名自动用移动 UA，显式 `--client` 优先 | P2 | 3.2 | 实测 m./www 分别命中移动/桌面 UA |
| 3.4 | [x] Cookie 文件支持：`--cookies FILE`（Netscape 格式），aria2c 侧导出 `--load-cookies` | P0 | 2.1 | 实测会员章节：无 cookie 403 / 带 cookie 200（http + aria2c 两路一致） |
| 3.5 | [x] 浏览器 cookie 直读：`--cookies-from-browser`——Chromium 系 DPAPI 解密（v10/v11，v20 明确报错+指引）、Firefox 直读 sqlite（含 WAL 合并） | P1 | 3.4 | 真实 DPAPI 加密→解密回环测试通过；真实 Firefox 库读取通过；锁库/缺库给明确报错与手动导出指引 |
| 3.6 | [ ] TLS/HTTP2 指纹加固（可选）：`curl_cffi` `--impersonate` | P2 | 3.1 | 待做（可选，届时定取舍） |
| 3.7 | [x] Cookie 安全：日志全程打码（`mask_headers`）、cookie 导出文件放工作目录 | P2 | 3.4 | 实测日志无 cookie 值 |
| 3.8 | [x] 反爬基础对策：403/429/503/52x 退避（尊重 `Retry-After`、指数+随机抖动）、可配置重试、`--sleep-requests` 随机化间隔 | P1 | 3.1 | 实测 503x2 -> 200，退避真实发生（2.1s） |

**里程碑验收**：带 cookie 抓会员章节、伪装成指定浏览器访问，日志零泄露敏感信息。—— [x] 2026-12-30 实测达成

---

## M4 · 多站点支持（可扩展提取器体系）

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 4.1 | [x] `extractor/bceacc.py`、`extractor/bie5.py`：现有两站专用提取器（只写差异选择器：URL 正则 + 标题模板 + 打分表收敛），Generic 降为兜底 | P0 | 1.3 | 实测真实域名选中专用提取器、输出与 Generic 路径一致 |
| 4.2 | [x] 提取器开发指南 `docs/writing-extractors.md`：信息字典约定、钩子表、注册即生效、测试模板、排查清单 | P1 | 1.2 | 文档含 3 种接入方式与完整钩子表 |
| 4.3 | [~] Generic 嗅探增强：元信息多来源（meta > h1 > 正则）、打分表可配置 | P1 | 1.3 | 已覆盖（钩子化），更多来源待新站点需求驱动 |
| 4.4 | [x] 站点差异抽象：META_*_KEYS / CONTENT_CANDIDATES / CHAPTER_HREF_RE / TOC_PAGE_RE / CH_TITLE_RE / _clean_page_title / _extract_meta 全部可覆盖钩子 | P1 | 4.1 | 单测：子类覆盖钩子生效、不复制代码 |
| 4.5 | [x] 编码与乱码处理增强：meta charset 优先于 chardet（且不让 requests 的 ISO-8859-1 默认值盖掉）、BOM、gbk/big5 别名归一、` `/全角空格排版清洗 | P1 | 0.3 | 单测：gbk/big5 meta charset 声明即正确解码 |
| 4.6 | [ ] JS 渲染兜底 `--render js`（吸收 Selenium 代码） | P2 | 3.1 | 待做（P2，届时定取舍） |
| 4.7 | [x] 提取器测试框架：注册表优先级/URL 匹配/标题模板/钩子覆盖/真实存档页基准 回归测试 | P1 | 1.2 | tests/test_extractors.py，pytest 一条命令回归 |
| 4.8 | [ ] 站点配置外置（YAML 描述选择器） | P2 | 4.4 | 待做（P2；现有钩子机制已覆盖 90% 场景） |

**里程碑验收**：新增一个笔趣阁镜像站的成本 = 1 个提取器文件（或 1 份 YAML），回归测试护航。

---

## M5 · 多输出格式

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 5.1 | [x] `postprocessor` 插件链重构：`PostProcessor` 基类（name/ext/supports_append/whole_book_only），`get_postprocessors()` 按 `--to` 组装，多格式并行输出 | P0 | 1.6 | 实测 `--to txt,md,html,epub` 一次跑出 4 格式 |
| 5.2 | [x] Markdown 输出（`.md`，YAML front-matter：title/author/description，引号转义） | P1 | 5.1 | 实测 front-matter 合法、`##` 分章、追加不重复 front-matter |
| 5.3 | [x] 单文件 HTML 输出（内嵌 CSS、`#ch-NNNN` 目录跳转、深色模式 prefers-color-scheme + 手动切换、回到顶部） | P1 | 5.1 | 实测 3 章节 + 跳转锚点 + 深色模式 |
| 5.4 | [x] EPUB 输出（ebooklib，元数据/目录/封面钩子） | P1 | 5.1 | 实测过结构校验：mimetype 规范（首条+不压缩）、container/OPF/nav、3 章 XHTML |
| 5.5 | [~] 分卷结构支持 | P2 | 5.2-5.4 | 待做（P2，需真实分卷书样本驱动） |
| 5.6 | [x] JSON 信息导出 `--write-info-json`（元数据 + 章条目，不含正文） | P1 | 1.1 | 实测导出合法 JSON |
| 5.7 | [ ] PDF 输出 | P2 | 5.3 | **结论：不做**——HTML 已可打印为 PDF（浏览器"打印→另存为 PDF"），避免 weasyprint 重依赖 |
| 5.8 | [x] 封面下载与嵌入（og:image → epub.set_cover，失败优雅降级 WARNING） | P2 | 5.4 | 实测：原站关站时封面失败不阻塞输出 |

**里程碑验收**：`--to txt,md,html,epub` 一次跑完产出 4 个格式，元数据一致。

---

## M6 · 批量与自动化运维

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 6.1 | [x] `-a/--batch-file` 批量 URL（支持 # 注释行、空行） | P0 | 0.2 | 实测 2 本书单批量处理，注释/空白正确忽略 |
| 6.2 | [x] 配置文件 `--config-location`（默认 `./biqudl.conf`，与选项同名，`[urls]` 段内置书单，命令行 > 配置 > 默认） | P1 | 0.2 | 实测配置驱动完整运行；单测覆盖优先级与类型解析 |
| 6.3 | [x] 运行报告 `--write-report FILE`（json：每书成功/失败/章节数/新章数/缺失/输出/错误） | P1 | 1.9 | 实测报告可供巡检（books_ok/books_failed 汇总） |
| 6.4 | [x] 退出码规范化（0 全成功 / 1 部分失败 / 2 全失败），单测锁定 | P1 | 6.3 | 实测三种退出码全验证 |
| 6.5 | [x] 无人值守文档 `docs/unattended.md`：Windows 计划任务 + cron + 巡检 + 告警示例 | P2 | 2.4, 6.1 | 可复制的定时任务配置 |
| 6.6 | [x] 书单订阅：`watch.txt` + `--update` 每日追更（配置文件 `[urls]` 亦可） | P2 | 2.4, 6.1 | 实测幂等：无更新时全跳过、退出码 0 |

**里程碑验收**：配置 + 存档 + 批量 + 更新模式 = 挂定时任务全自动追更多本书。

---

## M7 · 质量、文档与发布

| # | 任务 | 优先级 | 依赖 | DoD |
|---|------|--------|------|-----|
| 7.1 | [x] pytest 测试体系：utils/network/extractor/downloader/formats/automation 六大域 97 个测试；CI 工作流（ubuntu/windows × py3.10/3.13）；无数据集时优雅跳过（80 passed + 17 skipped 实测） | P0 | M1 | `pytest` 全绿，CI 可跑 |
| 7.2 | [x] README 重写：特性/安装/快速开始/命令行/配置/文档索引 | P0 | M1 | 新用户可快速上手 |
| 7.3 | [x] `docs/`：CLI 全选项参考、提取器开发指南、伪装与 cookie 指南、无人值守指南 | P1 | 4.2 | 文档与 `--help` 同步 |
| 7.4 | [x] 旧脚本退役：`testaria2.py`/`testaria2c.py` 归档 `legacy/`（含迁移说明与旧版缺陷记录） | P2 | M1 验收 | 目录整洁 |
| 7.5 | [x] 发布准备：版本号 0.1.0、CHANGELOG.md、`uv build` 出 sdist+wheel、全新 venv 安装验证 console 入口 | P2 | 7.1 | 可分发安装 |

---

## 依赖关系总览（实现顺序）

```
M0 骨架 ──► M1 核心流水线 ──► M2 健壮性(aria2c/存档)
                │                    │
                ├──► M3 伪装与cookie ─┤（3.4 依赖 2.1 的 aria2c cookie 传递）
                │                    │
                ├──► M4 多站点 ◄──────┘（4.x 依赖 1.x 与 3.x）
                │
                └──► M5 多格式（5.1 依赖 1.6）
M2+M6 ──► 无人值守自动化
M7 贯穿全程
```

## 当前状态

- [x] 设计方案（对照 yt-dlp 架构）已确认
- [x] M0 骨架 —— 2026-12-29 完成：包结构/CLI/工具/流水线骨架，10 个单测通过
- [x] M1 核心流水线 —— 2026-12-29 完成：提取器体系/Generic嗅探/子分页链合并/HTTP下载器/广告过滤/输出模板/章节范围/重试。
  **实测基准**：bcea.cc 与 bie5.cc 均已关站（HTTP 000），用旧项目 4600+ 张真实存档页搭夹具服务器端到端实测——
  951 章目录全中、广告残留 0、子分页 3 页合并完整（tests/test_real_pages.py 固化真实页面行为）。
  **修复旧工具 2 个真实缺陷**：①bie5 章节子分页 N_M.html 从未下载导致每章只有一半；②目录多分页互相覆盖。
- [x] M2 下载健壮性 —— 2026-12-30 完成：Aria2cDownloader（yt-dlp Aria2cFD 同款幂等参数）/下载器选择/下载存档/--update 追新/限速三参数/三重校验补下。
  **实测**（夹具服务器 + 真实存档页）：aria2c 重跑 0 鬼文件、二次运行 0 重复下载、删存档全量重下、追新 2/5 只下新章无缝追加、删缓存自动补齐、子分页链在 aria2c 路径同样完整。
  **实测暴露并修复 1 个真实 bug**：删存档强制重下时重试循环按缓存过滤 missing，导致已缓存文件被跳过——已固化为回归测试。34 个测试全绿。
- [x] M3 网络伪装与身份 —— 2026-12-30 完成：6 套浏览器伪装 profiles（sec-ch-ua 成套指纹）/ 移动站自动切换 / Netscape cookie 文件 / 浏览器 cookie 直读（DPAPI + WAL 合并）/ 反爬退避。
  **实测**（回显夹具 + 真实浏览器数据）：5 套指纹成套一致、无 cookie 会员章 403 → 带 cookie 200（http/aria2c 双路）、503 退避真实发生、真实 DPAPI 加密→解密回环通过、真实 Firefox 库读取通过。
  **实测暴露并修复 3 个真实 bug**：①浏览器锁库时 copy2 崩溃（多级兜底）；②Firefox profile 选错目录（LOCALAPPDATA 残留目录抢位）；③WAL 未合并导致读到空 cookie 库。53 个测试全绿。3.6 TLS 指纹（P2 可选）待定夺。
- [x] M4 多站点支持 —— 2026-12-30 完成：bceacc/bie5 专用提取器、提取器开发指南、站点差异钩子化（META_*_KEYS/CONTENT_CANDIDATES/标题模板等全覆盖）、编码增强（meta charset 优先）、提取器测试框架。
  **实测**（真实域名 + 真实存档页）：bcea.cc→bceacc、bie5.cc→bie5 精确选中（含镜像子域）、951 章目录、子分页链、标题模板剥离正确、广告 0；Generic 兜底保持零配置可用。
  **实测暴露并修复 1 个产品缺陷**：站点停放/反爬错误页解析出空正文时静默写入"成功"——现在正确报缺失。**修复 1 个设计缺陷**：IS_GENERIC 经继承泄漏导致专用提取器被误当 Generic 排序。69 个测试全绿。4.6 JS 渲染 / 4.8 YAML 配置（均 P2）待定夺。
- [x] M5 多输出格式 —— 2026-12-30 完成：PostProcessor 插件链（--to 多选并行）、Markdown（YAML front-matter）、单文件 HTML（目录跳转/深色模式）、EPUB（ebooklib 含封面钩子）、info-json、格式守卫。
  **实测**（真实页面端到端）：`--to txt,md,html,epub --write-info-json` 一次跑出 5 个文件且各自过质量校验（epub 过 mimetype 规范校验、md front-matter 合法、html 跳转锚点齐）；
  分章模板 × 多格式、`--update` txt+md 双格式追加（front-matter 不重复）、守卫（epub 拒分章模板 / --update 拒 html）全部符合预期。
  **实测暴露并修复 1 个 CLI 设计缺陷**：`--write-description` 默认关闭与设计本意（默认含简介）相反，改为 `--write-description/--no-description` 布尔开关默认开。84 个测试全绿。
  5.7 PDF 结论：**不做**（HTML 可打印为 PDF，避免 weasyprint 重依赖）；5.5 分卷（P2）待真实分卷书样本。
- [x] M6 批量与自动化 —— 2026-12-30 完成：-a 批量、biqudl.conf 配置文件（优先级 CLI>配置>默认）、运行报告 json、退出码规范化、无人值守文档（计划任务/cron/告警）、书单订阅。
  **实测**（夹具服务器全场景）：书单 2 本书批量跑通、配置驱动完整运行、追更 1 新/4 总只下新章（子分页链在追新模式同样生效）、
  无更新幂等跳过、三种退出码（0/1/2）全验证、报告含 per-book 结果供巡检。97 个测试全绿。
  **里程碑验收达成**：配置 + 存档 + 批量 + 更新模式 = 挂定时任务全自动追更多本书。
- [x] M7 质量与发布 —— 2026-12-30 完成：README 重写、docs 四篇（CLI/提取器/伪装cookie/无人值守）、旧脚本归档 legacy/、
  CI 工作流（2 OS × 2 Python）、CHANGELOG、`uv build` 出 sdist+wheel 并全新 venv 安装验证。
  **CI 模拟实测**：无数据集（干净 clone）时 80 passed + 17 skipped 优雅降级，exitcode 0。97 个测试全绿。
- [x] 上传 GitHub —— 2026-12-30 完成：https://github.com/yufangjie1643/biqvge
  （Public，main 分支，commit 5c49eca；安全核查：版权内容/二进制/缓存均未上传）

## 全部里程碑完成（2026-12-30）

M0 骨架 → M1 核心流水线 → M2 下载健壮性 → M3 网络伪装与身份 → M4 多站点支持 →
M5 多输出格式 → M6 批量与自动化 → M7 质量与发布 → GitHub 发布。97 个测试全绿。
