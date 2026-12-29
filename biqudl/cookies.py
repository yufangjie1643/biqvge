"""Cookie 加载（M3：3.4 文件 / 3.5 浏览器直读）。

  - --cookies FILE            Netscape 格式 cookie 文件（yt-dlp 同款格式）
  - --cookies-from-browser    从本机浏览器读取：
        chrome/edge/brave/vivaldi/chromium  Windows 上走 DPAPI 解密（v10/v11）
        firefox                             直接读 cookies.sqlite
    （v20+ app-bound encryption 见 load_browser_cookies 的说明）

安全约定：任何日志都不打印 cookie 值。
"""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import sys
import tempfile
from http.cookiejar import Cookie, MozillaCookieJar
from pathlib import Path

__all__ = ["load_cookie_jar", "load_browser_cookies", "parse_netscape_file"]

log = logging.getLogger("biqudl.cookies")

# 浏览器 -> (cookie 库相对路径, 是否 Chromium 系, 主目录 local/roaming)
_BROWSER_PATHS = {
    "chrome": ("Google/Chrome/User Data", True, "local"),
    "edge": ("Microsoft/Edge/User Data", True, "local"),
    "brave": ("BraveSoftware/Brave-Browser/User Data", True, "local"),
    "vivaldi": ("Vivaldi/User Data", True, "local"),
    "chromium": ("Chromium/User Data", True, "local"),
    # Firefox 的 profile 规范位置在 APPDATA（roaming），LOCALAPPDATA 可能有残留空目录
    "firefox": ("Mozilla/Firefox/Profiles", False, "roaming"),
}


class CookieLoadError(RuntimeError):
    """cookie 加载失败，message 中含手动导出指引。"""


MANUAL_HINT = (
    "可手动导出 cookie：浏览器扩展如「Get cookies.txt LOCALLY」导出 Netscape "
    "格式文件，再用 --cookies FILE 指定。"
)


# ---- 入口 ----

def load_cookie_jar(params: dict) -> MozillaCookieJar | None:
    """按参数加载 cookie，返回可更新进 session 的 jar（无则 None）。"""
    if params.get("cookies"):
        return parse_netscape_file(params["cookies"])
    if params.get("cookies_from_browser"):
        spec = params["cookies_from_browser"]
        browser, _, profile = spec.partition(":")
        cookies = load_browser_cookies(browser.strip(), profile.strip() or None)
        jar = MozillaCookieJar()
        for c in cookies:
            jar.set_cookie(c)
        return jar
    return None


# ---- 3.4 Netscape 文件 ----

def parse_netscape_file(path: str | Path) -> MozillaCookieJar:
    """解析 Netscape 格式 cookie 文件（浏览器扩展导出的标准格式）。"""
    path = Path(path)
    if not path.exists():
        raise CookieLoadError(f"cookie 文件不存在: {path}\n{MANUAL_HINT}")
    jar = MozillaCookieJar(str(path))
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except Exception as e:
        raise CookieLoadError(f"cookie 文件解析失败: {path}: {e}\n{MANUAL_HINT}") from e
    log.debug("从文件加载 %d 条 cookie: %s", len(jar), path.name)
    return jar


# ---- 3.5 浏览器直读 ----

def load_browser_cookies(browser: str, profile: str | None = None) -> list[Cookie]:
    """从本机浏览器读取全部 cookie（值已解密）。"""
    browser = browser.strip().lower()
    if browser not in _BROWSER_PATHS:
        raise CookieLoadError(
            f"不支持的浏览器: {browser}（可选: {', '.join(sorted(_BROWSER_PATHS))}）\n"
            f"{MANUAL_HINT}")
    rel, is_chromium, home_kind = _BROWSER_PATHS[browser]
    if is_chromium:
        return _load_chromium(rel, browser, profile, home_kind)
    return _load_firefox(rel, profile, home_kind)


def _user_data_root(rel: str, home_kind: str = "local") -> Path:
    if sys.platform == "win32":
        roaming = os.environ.get("APPDATA", "")
        local = os.environ.get("LOCALAPPDATA", "")
        # 按浏览器的规范主目录优先，找不到再退让
        order = (local, roaming) if home_kind == "local" else (roaming, local)
        for base in order:
            p = Path(base) / rel
            if p.exists():
                return p
        raise CookieLoadError(
            f"找不到浏览器 cookie 目录（{rel}）\n{MANUAL_HINT}")
    # 非 Windows 走常见路径（macOS/Linux）
    home = Path.home()
    candidates = {
        "Mozilla/Firefox/Profiles": home / ".mozilla/firefox",
        "Google/Chrome/User Data": home / ".config/google-chrome",
    }
    p = candidates.get(rel, home / ".config")
    if not p.exists():
        raise CookieLoadError(f"找不到浏览器 cookie 目录: {p}\n{MANUAL_HINT}")
    return p


def _pick_profile_dir(root: Path, profile: str | None, chromium: bool) -> Path:
    """选 profile 目录：显式指定 > Default > 第一个候选。"""
    if profile:
        p = root / profile
        if p.exists():
            return p
        raise CookieLoadError(f"profile 不存在: {p}\n{MANUAL_HINT}")
    if chromium:
        p = root / "Default"
        if p.exists():
            return p
        # 有些用户用 Profile 1/2
        for cand in sorted(root.glob("Profile *")):
            if (cand / "Network" / "Cookies").exists() or (cand / "Cookies").exists():
                return cand
        raise CookieLoadError(f"找不到默认 profile: {root}\n{MANUAL_HINT}")
    # firefox：有 cookies.sqlite 的 profile 优先
    dirs = sorted(d for d in root.iterdir() if d.is_dir())
    for d in dirs:
        if (d / "cookies.sqlite").exists():
            return d
    if not dirs:
        raise CookieLoadError(f"找不到 Firefox profile: {root}\n{MANUAL_HINT}")
    return dirs[0]


def _open_sqlite_copy(db_path: Path) -> sqlite3.Connection:
    """复制后打开（浏览器运行中会锁库），多级兜底：

    1. shutil.copy2 —— 浏览器未运行时最快
    2. 手动读字节 —— 部分锁只挡 CopyFile2 不挡读
    3. immutable=1 直连 —— sqlite 忽略锁读取
    """
    if not db_path.exists():
        raise CookieLoadError(f"cookie 数据库不存在: {db_path}\n{MANUAL_HINT}")
    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    tmp.close()
    tmp_path = Path(tmp.name)

    def _copy_with_journal() -> None:
        """复制主库 + WAL/SHM（数据常在未合并的 WAL 里，漏掉会读到空库）。"""
        shutil.copy2(db_path, tmp_path)
        for suffix in ("-wal", "-shm"):
            side = Path(str(db_path) + suffix)
            if side.exists():
                shutil.copy2(side, Path(str(tmp_path) + suffix))

    try:
        try:
            _copy_with_journal()
        except OSError:
            # 浏览器运行中锁库：直接读字节（含 WAL）
            tmp_path.write_bytes(db_path.read_bytes())
            for suffix in ("-wal", "-shm"):
                side = Path(str(db_path) + suffix)
                if side.exists():
                    try:
                        Path(str(tmp_path) + suffix).write_bytes(side.read_bytes())
                    except OSError:
                        pass
    except OSError:
        # 仍失败：immutable 直连源库（sqlite 忽略锁）
        try:
            uri = db_path.resolve().as_uri() + "?immutable=1"
            return sqlite3.connect(uri, uri=True)
        except sqlite3.Error as e:
            raise CookieLoadError(
                f"cookie 数据库被浏览器锁定且无法读取: {db_path}: {e}\n"
                f"请关闭浏览器后重试。\n{MANUAL_HINT}") from e
    try:
        return sqlite3.connect(f"file:{tmp.name}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise CookieLoadError(f"cookie 数据库打开失败: {db_path}: {e}\n{MANUAL_HINT}") from e


def _load_chromium(rel: str, browser: str, profile: str | None,
                   home_kind: str = "local") -> list[Cookie]:
    root = _user_data_root(rel, home_kind)
    prof = _pick_profile_dir(root, profile, chromium=True)
    db = prof / "Network" / "Cookies"
    if not db.exists():
        db = prof / "Cookies"  # 老版本布局
    conn = _open_sqlite_copy(db)
    try:
        rows = conn.execute(
            "SELECT host_key, name, value, encrypted_value, path, "
            "expires_utc, is_secure FROM cookies"
        ).fetchall()
    finally:
        conn.close()

    decryptor = _dpapi_decryptor()
    out: list[Cookie] = []
    skipped_v20 = 0
    for host, name, value, enc_value, path, expires_utc, secure in rows:
        raw = enc_value or b""
        if raw[:3] == b"v20":
            # Chrome 127+ app-bound encryption，DPAPI 不再适用
            skipped_v20 += 1
            continue
        if raw[:3] in (b"v10", b"v11", b"v12"):
            try:
                plain = decryptor(raw[3:]).decode("utf-8", errors="replace")
            except Exception:
                continue
        else:
            plain = value or ""
        if not plain:
            continue
        out.append(_make_cookie(host, name, plain, path or "/", expires_utc, bool(secure)))

    if skipped_v20 and not out:
        raise CookieLoadError(
            f"浏览器 {browser} 的 cookie 使用 v20 app-bound encryption（Chrome 127+），"
            f"无法直接解密。\n请用浏览器扩展导出 Netscape 格式后 --cookies 指定。\n"
            f"{MANUAL_HINT}")
    if skipped_v20:
        log.warning("跳过 %d 条 v20 app-bound cookie（Chrome 127+），其余 %d 条已加载",
                    skipped_v20, len(out))
    log.debug("从 %s 读取 %d 条 cookie", browser, len(out))
    return out


def _load_firefox(rel: str, profile: str | None,
                  home_kind: str = "roaming") -> list[Cookie]:
    root = _user_data_root(rel, home_kind)
    prof = _pick_profile_dir(root, profile, chromium=False)
    conn = _open_sqlite_copy(prof / "cookies.sqlite")
    try:
        rows = conn.execute(
            "SELECT host, name, value, path, expiry, isSecure FROM moz_cookies"
        ).fetchall()
    finally:
        conn.close()
    out = [
        _make_cookie(host, name, value, path or "/", expiry, bool(secure))
        for host, name, value, path, expiry, secure in rows
    ]
    log.debug("从 firefox 读取 %d 条 cookie", len(out))
    return out


def _make_cookie(host: str, name: str, value: str, path: str,
                 expires: int, secure: bool) -> Cookie:
    # Chromium 的 expires_utc 是 1601 纪元的微秒；Firefox/Unix 是秒
    if expires and expires > 10 ** 12:
        expires = expires // 1_000_000 - 11_644_473_600
    return Cookie(
        version=0, name=name, value=value, port=None, port_specified=False,
        domain=host, domain_specified=bool(host), domain_initial_dot=host.startswith("."),
        path=path, path_specified=True, secure=secure, expires=int(expires or 0),
        discard=not expires, comment=None, comment_url=None, rest={},
    )


# ---- Windows DPAPI ----

def _dpapi_decryptor():
    """返回 callable(bytes) -> bytes。Windows 用 CryptUnprotectData，其它平台报错。"""
    if sys.platform != "win32":
        raise CookieLoadError(
            "浏览器 cookie 解密仅在 Windows 上受支持\n" + MANUAL_HINT)

    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    def decrypt(data: bytes) -> bytes:
        in_buf = ctypes.create_string_buffer(data)
        blob_in = DATA_BLOB(len(data),
                            ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
        blob_out = DATA_BLOB()
        if not crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out),
        ):
            raise OSError("CryptUnprotectData 失败")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)

    return decrypt


def _dpapi_encryptor_for_test():
    """测试用：CryptProtectData 加密（与 _dpapi_decryptor 对称）。"""
    if sys.platform != "win32":
        raise CookieLoadError("DPAPI 仅 Windows")
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    def encrypt(data: bytes) -> bytes:
        in_buf = ctypes.create_string_buffer(data)
        blob_in = DATA_BLOB(len(data),
                            ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
        blob_out = DATA_BLOB()
        if not crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out),
        ):
            raise OSError("CryptProtectData 失败")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)

    return encrypt
