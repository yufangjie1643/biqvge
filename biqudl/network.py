"""网络层：统一 Session、浏览器伪装、cookie、反爬退避（M3）。

所有 HTTP 访问都从这里走：
  - 浏览器伪装：--client 生成整套请求头指纹（UA 与 sec-ch-ua 系列保持一致）
  - cookie：--cookies（Netscape 文件）/ --cookies-from-browser（浏览器直读）
  - 反爬：403/429/503 指数退避（尊重 Retry-After，带随机抖动）
  - 调试：-v 时 dump 请求头（cookie 值自动打码）
"""

from __future__ import annotations

import logging
import random
import time

import requests

from .utils import detect_encoding

__all__ = ["Fetcher", "fetch_page", "build_headers", "CLIENT_PROFILES",
           "mask_headers", "DEFAULT_USER_AGENT"]

log = logging.getLogger("biqudl.network")

# 需要退避重试的状态码（反爬常见）
RETRY_STATUSES = {403, 429, 503, 520, 521, 522, 523, 524}

# Accept-Encoding：requests 自带 gzip/deflate；brotli 有解码器才敢声明 br
try:
    import brotli  # noqa: F401
    _ENCODING = "gzip, deflate, br"
except ImportError:
    _ENCODING = "gzip, deflate"


def _profile(ua: str, extra: dict | None = None) -> dict:
    h = {"User-Agent": ua, "Accept-Encoding": _ENCODING}
    h.update(extra or {})
    return h


# 浏览器伪装 profiles：整套请求头指纹（UA 与客户端提示头保持一致）
CLIENT_PROFILES: dict[str, dict] = {
    "chrome": {
        "headers": _profile(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            {
                "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", '
                             '"Not_A Brand";v="24"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "sec-fetch-dest": "document",
                "sec-fetch-mode": "navigate",
                "sec-fetch-site": "none",
                "sec-fetch-user": "?1",
                "Upgrade-Insecure-Requests": "1",
            },
        ),
    },
    "edge": {
        "headers": _profile(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
            {
                "sec-ch-ua": '"Microsoft Edge";v="131", "Chromium";v="131", '
                             '"Not_A Brand";v="24"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "sec-fetch-dest": "document",
                "sec-fetch-mode": "navigate",
                "sec-fetch-site": "none",
                "sec-fetch-user": "?1",
                "Upgrade-Insecure-Requests": "1",
            },
        ),
    },
    "firefox": {
        "headers": _profile(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
            "Gecko/20100101 Firefox/133.0",
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "image/avif,image/webp,image/png,image/svg+xml,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.8,en-US;q=0.5,en;q=0.3",
                "Upgrade-Insecure-Requests": "1",
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "none",
                "Sec-Fetch-User": "?1",
                "Priority": "u=0, i",
            },
        ),
    },
    "safari": {
        "headers": _profile(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/18.1 Safari/605.1.15",
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ),
    },
    "ios": {
        "headers": _profile(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 "
            "Mobile/15E148 Safari/604.1",
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            },
        ),
    },
    "android": {
        "headers": _profile(
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
            {
                "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", '
                             '"Not_A Brand";v="24"',
                "sec-ch-ua-mobile": "?1",
                "sec-ch-ua-platform": '"Android"',
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                          "image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "sec-fetch-dest": "document",
                "sec-fetch-mode": "navigate",
                "sec-fetch-site": "none",
                "sec-fetch-user": "?1",
                "Upgrade-Insecure-Requests": "1",
            },
        ),
    },
}

# 兼容旧引用
DEFAULT_USER_AGENT = CLIENT_PROFILES["chrome"]["headers"]["User-Agent"]

_MOBILE_HOST_PREFIXES = ("m.", "wap.", "mobile.")


def build_headers(params: dict | None = None, url: str | None = None,
                  referer: str | None = None) -> dict[str, str]:
    """按 --client profile 构造整套请求头。

    - --user-agent 覆盖 profile 的 UA
    - 未显式指定 --client 且目标是移动站（m./wap.）时自动换移动 UA（3.3）
    """
    params = params or {}
    client = params.get("client")
    if client is None and url:
        host = url.split("://", 1)[-1].split("/", 1)[0].lower()
        if host.startswith(_MOBILE_HOST_PREFIXES):
            client = "android"
    client = client or "chrome"
    if client not in CLIENT_PROFILES:
        raise ValueError(
            f"未知的 --client: {client}（可选: {', '.join(sorted(CLIENT_PROFILES))}）")
    headers = dict(CLIENT_PROFILES[client]["headers"])
    if params.get("user_agent"):
        headers["User-Agent"] = params["user_agent"]
    if referer:
        headers["Referer"] = referer
    return headers


def mask_headers(headers: dict[str, str]) -> str:
    """调试输出：cookie 值打码（保留 cookie 名便于排查）。"""
    parts = []
    for k, v in headers.items():
        if k.lower() in ("cookie", "authorization"):
            names = [c.split("=", 1)[0].strip() for c in v.split(";") if "=" in c]
            v = "; ".join(f"{n}=***" for n in names) if names else "***"
        parts.append(f"{k}: {v}")
    return "{" + ", ".join(parts) + "}"


class Fetcher:
    """统一抓取器：profile 请求头 + cookie + 反爬退避。"""

    def __init__(self, params: dict | None = None, **legacy):
        # 兼容旧签名 Fetcher(user_agent=..., retries=..., proxy=..., sleep=...)
        params = dict(params or {})
        if "user_agent" in legacy:
            params["user_agent"] = legacy["user_agent"]
        if "retries" in legacy:
            params["retries"] = legacy["retries"]
        if "proxy" in legacy:
            params["proxy"] = legacy["proxy"]
        if "sleep" in legacy:
            params["sleep_requests"] = legacy["sleep"]

        self.retries = max(1, int(params.get("retries") or 3))
        self.timeout = float(params.get("timeout") or 15.0)
        self.sleep = float(params.get("sleep_requests") or 0.0)
        self.headers = build_headers(params)

        self.session = requests.Session()
        self.session.headers.update(self.headers)
        if params.get("proxy"):
            self.session.proxies.update(
                {"http": params["proxy"], "https": params["proxy"]})

        # cookie（3.4/3.5）：文件或浏览器直读
        from . import cookies as cookies_mod
        self.cookies = cookies_mod.load_cookie_jar(params)
        if self.cookies is not None:
            self.session.cookies.update(self.cookies)
            log.debug("已加载 %d 条 cookie（值已打码）",
                      len(self.cookies))

    # ---- 抓取 ----

    def fetch_text(self, url: str, referer: str | None = None) -> str:
        """抓取 URL 并返回正确解码的文本。403/429/503 自动退避重试。"""
        headers = {"Referer": referer} if referer else {}
        last_err: Exception | None = None
        for attempt in range(self.retries):
            try:
                if self.sleep:
                    time.sleep(self.sleep * (0.8 + 0.4 * random.random()))
                resp = self.session.get(url, timeout=self.timeout, headers=headers)
                log.debug("GET %s -> %d, headers=%s", url, resp.status_code,
                          mask_headers(dict(self.session.headers, **headers)))
                if resp.status_code in RETRY_STATUSES and attempt < self.retries - 1:
                    wait = self._backoff(resp, attempt)
                    log.warning("被拒 %d: %s — 退避 %.1fs（第 %d 次）",
                                resp.status_code, url, wait, attempt + 1)
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                raw = resp.content
                # 4.5：meta charset 优先（requests 无 charset 头时 resp.encoding
                # 是 ISO-8859-1 默认值，会盖掉站点声明的编码）
                if "html" in resp.headers.get("Content-Type", "") or b"<meta" in raw[:4096]:
                    encoding = detect_encoding(raw)
                else:
                    encoding = resp.encoding if resp.encoding else detect_encoding(raw)
                try:
                    return raw.decode(encoding, errors="replace")
                except LookupError:
                    return raw.decode("utf-8", errors="replace")
            except requests.RequestException as e:
                last_err = e
                if attempt < self.retries - 1:
                    wait = min(2 ** attempt * 0.5, 8.0) * (0.8 + 0.4 * random.random())
                    log.warning("抓取失败（第 %d 次）: %s — %s，%.1fs 后重试",
                                attempt + 1, url, e, wait)
                    time.sleep(wait)
        raise RuntimeError(f"抓取失败（已重试 {self.retries} 次）: {url}: {last_err}")

    @staticmethod
    def _backoff(resp: requests.Response, attempt: int) -> float:
        """退避时长：优先 Retry-After，否则指数 + 随机抖动。"""
        ra = resp.headers.get("Retry-After")
        if ra:
            try:
                return min(float(ra), 30.0)
            except ValueError:
                pass
        return min(2 ** attempt * 1.0, 16.0) * (0.8 + 0.4 * random.random())


# 模块级默认实例（按需替换为 params 版本）
_default = Fetcher()


def fetch_page(url: str) -> str:
    return _default.fetch_text(url)
