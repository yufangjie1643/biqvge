"""M3 网络伪装与身份测试：profiles、cookie、反爬退避。"""
import sys
from http.cookiejar import MozillaCookieJar
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.cookies import CookieLoadError, load_browser_cookies, parse_netscape_file
from biqudl.network import (CLIENT_PROFILES, Fetcher, build_headers,
                            mask_headers)


class TestClientProfiles:
    def test_all_profiles_have_consistent_ua_and_secch(self):
        """UA 与 sec-ch-ua 必须自我一致（伪装核心要求）。"""
        for name, prof in CLIENT_PROFILES.items():
            h = prof["headers"]
            ua = h["User-Agent"]
            assert "Mozilla/5.0" in ua, name
            if "sec-ch-ua" in h:
                # sec-ch-ua-mobile 与 UA 的 Mobile 语义一致
                is_mobile_ua = "Mobile" in ua
                is_mobile_hint = h["sec-ch-ua-mobile"] == "?1"
                assert is_mobile_ua == is_mobile_hint, \
                    f"{name}: UA 与 sec-ch-ua-mobile 不一致"

    def test_chrome_secch_version_matches_ua(self):
        h = CLIENT_PROFILES["chrome"]["headers"]
        ua_ver = h["User-Agent"].split("Chrome/")[1].split(".")[0]
        assert f'v="{ua_ver}"' in h["sec-ch-ua"], "Chrome 版本号要与 sec-ch-ua 一致"

    def test_build_headers_override_ua(self):
        h = build_headers({"user_agent": "CUSTOM-UA", "client": "chrome"})
        assert h["User-Agent"] == "CUSTOM-UA"

    def test_build_headers_referer(self):
        h = build_headers({"client": "firefox"}, referer="https://x/1.html")
        assert h["Referer"] == "https://x/1.html"
        # firefox 不该出现 Chromium 的 sec-ch-ua
        assert "sec-ch-ua" not in h

    def test_mobile_site_auto_switch(self):
        """3.3：未指定 --client 时 m. 域名自动用移动 UA。"""
        h = build_headers({}, url="https://m.example.com/kan/1/")
        assert "Mobile" in h["User-Agent"]
        h2 = build_headers({}, url="https://www.example.com/kan/1/")
        assert "Mobile" not in h2["User-Agent"]
        # 显式指定则尊重
        h3 = build_headers({"client": "chrome"}, url="https://m.example.com/")
        assert "Mobile" not in h3["User-Agent"]

    def test_unknown_client(self):
        with pytest.raises(ValueError):
            build_headers({"client": "netscape"})

    def test_ios_profile(self):
        h = CLIENT_PROFILES["ios"]["headers"]
        assert "iPhone" in h["User-Agent"]
        assert "sec-ch-ua" not in h  # iOS Safari 无 client hints


class TestMaskHeaders:
    def test_cookie_masked(self):
        s = mask_headers({"Cookie": "uid=secret123; token=abc", "User-Agent": "UA"})
        assert "secret123" not in s and "abc" not in s
        assert "uid=***" in s and "token=***" in s

    def test_plain_headers_visible(self):
        s = mask_headers({"User-Agent": "UA-TEST"})
        assert "UA-TEST" in s


class TestCookies:
    def test_parse_netscape(self, tmp_path):
        f = tmp_path / "c.txt"
        f.write_text(
            "# Netscape HTTP Cookie File\n"
            ".example.com\tTRUE\t/\tTRUE\t1893456000\tuid\tv1\n"
            "example.com\tFALSE\t/kan\tFALSE\t0\tsid\tv2\n",
            encoding="utf-8")
        jar = parse_netscape_file(f)
        names = {c.name: c.value for c in jar}
        assert names == {"uid": "v1", "sid": "v2"}

    def test_missing_file_hint(self, tmp_path):
        with pytest.raises(CookieLoadError) as e:
            parse_netscape_file(tmp_path / "nope.txt")
        assert "Netscape" in str(e.value)  # 报错含手动导出指引

    def test_unsupported_browser(self):
        with pytest.raises(CookieLoadError) as e:
            load_browser_cookies("mosaic")
        assert "Netscape" in str(e.value)

    def test_no_browser_db_hint(self, tmp_path, monkeypatch):
        """找不到 cookie 库时报错给指引而不是崩溃。"""
        import biqudl.cookies as ck
        monkeypatch.setattr(ck, "_user_data_root",
                            lambda rel, *a, **k: tmp_path / "nonexistent")
        with pytest.raises(CookieLoadError):
            load_browser_cookies("chrome")

    def test_firefox_roundtrip(self, tmp_path, monkeypatch):
        """用合成 cookies.sqlite 验证 Firefox 读取路径。"""
        import sqlite3
        import biqudl.cookies as ck
        root = tmp_path / "profiles"
        prof = root / "abcd.default-release"
        prof.mkdir(parents=True)
        conn = sqlite3.connect(prof / "cookies.sqlite")
        conn.execute(
            "CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT, "
            "path TEXT, expiry INTEGER, isSecure INTEGER)")
        conn.execute(
            "INSERT INTO moz_cookies VALUES ('.example.com','uid','v1','/',1893456000,1)")
        conn.commit()
        conn.close()
        monkeypatch.setattr(ck, "_user_data_root", lambda rel, *a, **k: root)
        out = load_browser_cookies("firefox")
        assert [(c.name, c.value) for c in out] == [("uid", "v1")]

    def test_firefox_wal_read(self, tmp_path, monkeypatch):
        """回归：数据在未合并 WAL 时也要能读到（实测踩过的坑）。"""
        import sqlite3
        import biqudl.cookies as ck
        root = tmp_path / "profiles"
        prof = root / "abcd.default"
        prof.mkdir(parents=True)
        db = prof / "cookies.sqlite"
        conn = sqlite3.connect(db)
        conn.execute(
            "CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT, "
            "path TEXT, expiry INTEGER, isSecure INTEGER)")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            "INSERT INTO moz_cookies VALUES ('.x.com','wal_cookie','v9','/',1893456000,0)")
        conn.commit()  # 不 close：数据留在 WAL
        monkeypatch.setattr(ck, "_user_data_root", lambda rel, *a, **k: root)
        out = load_browser_cookies("firefox")
        assert [(c.name, c.value) for c in out] == [("wal_cookie", "v9")]
        conn.close()

    @pytest.mark.skipif(sys.platform != "win32", reason="DPAPI 仅 Windows")
    def test_chromium_dpapi_roundtrip(self, tmp_path, monkeypatch):
        """用真实 DPAPI（CryptProtectData）加密合成 Chromium 库，验证解密链路。"""
        import sqlite3
        import biqudl.cookies as ck
        # 真实 DPAPI 加密
        encrypt = ck._dpapi_encryptor_for_test()
        enc_value = b"v10" + encrypt("secret-vip-token".encode())
        root = tmp_path / "User Data"
        prof = root / "Default" / "Network"
        prof.mkdir(parents=True)
        conn = sqlite3.connect(prof / "Cookies")
        conn.execute(
            "CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT, "
            "encrypted_value BLOB, path TEXT, expires_utc INTEGER, is_secure INTEGER)")
        conn.execute(
            "INSERT INTO cookies VALUES ('.example.com','VIP','',(?),'/',13300000000000000,0)",
            (enc_value,))
        conn.commit()
        conn.close()
        monkeypatch.setattr(ck, "_user_data_root", lambda rel, *a, **k: root)
        out = load_browser_cookies("chrome")
        assert [(c.name, c.value) for c in out] == [("VIP", "secret-vip-token")]

    @pytest.mark.skipif(sys.platform != "win32", reason="DPAPI 仅 Windows")
    def test_chromium_v20_gives_guidance(self, tmp_path, monkeypatch):
        """v20 app-bound cookie 无法解密时必须给手动导出指引。"""
        import sqlite3
        import biqudl.cookies as ck
        root = tmp_path / "User Data"
        prof = root / "Default" / "Network"
        prof.mkdir(parents=True)
        conn = sqlite3.connect(prof / "Cookies")
        conn.execute(
            "CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT, "
            "encrypted_value BLOB, path TEXT, expires_utc INTEGER, is_secure INTEGER)")
        conn.execute(
            "INSERT INTO cookies VALUES ('.x.com','a','',(?),'/',0,0)",
            (b"v20" + b"\x00" * 32,))
        conn.commit()
        conn.close()
        monkeypatch.setattr(ck, "_user_data_root", lambda rel, *a, **k: root)
        with pytest.raises(CookieLoadError) as e:
            load_browser_cookies("chrome")
        assert "Netscape" in str(e.value)


class TestFetcherCompat:
    def test_legacy_kwargs(self):
        f = Fetcher(user_agent="LEGACY-UA", retries=2, proxy=None, sleep=0)
        assert f.headers["User-Agent"] == "LEGACY-UA"
        assert f.retries == 2

    def test_params_dict(self):
        f = Fetcher({"client": "ios", "retries": 5})
        assert "iPhone" in f.headers["User-Agent"]
        assert f.retries == 5


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
