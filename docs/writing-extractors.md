# 提取器开发指南

> 目标：按本文档 **30 分钟**接入一个新笔趣阁镜像站。所有约定都有回归测试护航
> （`tests/test_extractors.py`）。

## 架构：提取器只做一件事

提取器把页面解析成**信息字典**，不下载、不写文件（对应 yt-dlp 的 `InfoExtractor`）：

```python
{
  '_type': 'novel',           # 一本书
  'id': '94854',              # 书 ID（缓存/存档用）
  'title': '乱世书',
  'author': '姬叉',
  'description': '...',
  'entries': [                # 一章一个条目
    {'_type': 'chapter', 'id': '850', 'index': 1,
     'title': '第八百二十六章 神魂分离', 'url': 'https://.../850.html'},
    ...
  ],
}
```

章节页解析单独走 `parse_chapter_page(html, base_url, title)`，返回
`{'title', 'content', 'next_href'}`；`next_href` 指向同章子分页（`N_M.html`）
或下一章，core 流水线自动链式跟随合并。

## 三种接入方式（由快到慢）

### 1. 什么都不做 —— Generic 兜底

`GenericNovelIE` 按笔趣阁通用模板嗅探（og:novel meta、正文容器打分、目录发现）。
标准模板站直接可用：

```bash
biqudl https://new-mirror.example/kan/12345/
```

### 2. 覆盖钩子 —— 大多数新站（推荐）

新建 `biqudl/extractor/你的站.py`，继承 `GenericNovelIE` 只覆盖差异：

```python
"""xx站专用提取器。

真实结构（据 N 章存档定型）：
  - URL:   https://xx.example/kan/<book_id>/
  - 标题:  章名-书名-站点
  - 正文:   <div id="chaptercontent">
"""
from . import register_extractor
from .generic import GenericNovelIE

@register_extractor
class XxIE(GenericNovelIE):
    IE_NAME = "xx"
    _VALID_URL = r"^https?://(?:www\.)?xx\.example/kan/\d+"

    # 只覆盖有差异的钩子
    META_TITLE_KEYS = ["og:novel:book_name", "og:title"]
    CONTENT_CANDIDATES = [("id", "chaptercontent"), ("class", "Readarea")]
```

**可覆盖钩子一览**：

| 钩子 | 用途 | 默认 |
|---|---|---|
| `_VALID_URL` | 能处理的书籍页 URL 正则（必须覆盖） | `^https?://` |
| `IE_NAME` | 提取器名（日志/info 用，必须唯一） | `generic` |
| `META_TITLE_KEYS` / `META_AUTHOR_KEYS` / `META_DESC_KEYS` | 元信息来源 meta 键列表 | og:novel 系 |
| `CONTENT_CANDIDATES` | 正文容器打分表 `[(id/class, name), ...]` | 9 个常见容器 |
| `CHAPTER_HREF_RE` | 章节链接模式（捕获组 1 = 章节 ID） | `N.html` |
| `TOC_PAGE_RE` | 目录分页链接模式 | list/index/mulu |
| `CH_TITLE_RE` | 章节标题启发（去重时择优） | 第X章/序章/… |
| `_extract_meta(html)` | 元信息提取 | meta > h1 > 正则 |
| `_clean_page_title(html)` | 章节标题模板（书名-章名-站点等） | 两种模板启发 |
| `_toc_pages(html, url, base)` | 目录分页发现 | list*.html 合并 |
| `parse_chapter_page(...)` | 章节页解析 | 通用正文提取 |

### 3. 继承 `NovelInfoExtractor` —— 完全不同的模板

参考 `biqudl/extractor/common.py` 的基类方法
（`_download_webpage` / `_search_regex` / `_html_search_meta`），实现
`real_extract(url)` 与 `parse_chapter_page(...)`。

## 注册即生效

`@register_extractor` 装饰器自动注册，**不需要改任何核心代码**：

- 专用提取器排在 `GenericNovelIE` 前面，先匹配先生效
- `GenericNovelIE` 永远垫底兜底
- 镜像子域多变时正则用 `[^/]*站点名`（参考 `bie5.py`）

唯一要动的公共文件：`biqudl/extractor/__init__.py` 的 `import_extractors()`
加一行 `from . import 你的站  # noqa: F401`。

## 广告过滤

正文广告行由 `postprocessor/adfilter.py` 的正则集合统一过滤。
新站特有广告在 `DEFAULT_AD_PATTERNS` 追加，或后续扩展
（计划：提取器声明 `AD_PATTERNS`）。

## 测试要求

新提取器必须带回归测试（照抄 `tests/test_extractors.py` 的模式）：

1. **fixture**：保留 1 张目录页 + 2 张章节页（真实存档）到测试夹具
2. **期望信息字典**：断言书名/作者/章节数/首章标题
3. **标题模板**：断言 `parse_chapter_page` 的标题与 `next_href`
4. **注册表**：断言 `get_extractor_for(你的URL) is 你的类`

```bash
.venv\Scripts\python.exe -m pytest tests/test_extractors.py -v
```

## 排查清单

| 症状 | 检查 |
|---|---|
| 书名是 `<title>` 残留 | `_clean_page_title` 的标题模板拆分 |
| 章节数不对 | `CHAPTER_HREF_RE` 是否误收导航链接；`CH_TITLE_RE` 择优逻辑 |
| 正文含导航/推荐块 | `CONTENT_CANDIDATES` 打分表收敛到正文容器 |
| 每章只有前几百字 | 章节有子分页——`next_href` 应指向 `N_M.html`（core 自动跟随） |
| 乱码 | 站点 meta charset 是否被识别（`biqudl.utils.detect_encoding`） |
| 403/503 | `--client` 换伪装 profile、`--cookies-from-browser` 带登录态 |
