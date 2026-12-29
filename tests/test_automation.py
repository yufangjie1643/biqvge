"""M6 批量与自动化测试：配置文件、批量、运行报告、退出码。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.cli import main, parse_output_formats
from biqudl.config import load_config, merge_params
from biqudl.core import BiqugeDL


class TestConfigFile:
    def test_parse(self, tmp_path):
        f = tmp_path / "biqudl.conf"
        f.write_text(
            "# 注释\n"
            "to = txt,md\n"
            "client = ios\n"
            "concurrent-fragments = 5\n"
            "sleep_requests = 0.5\n"
            "update = true\n"
            "未知项 = x\n"
            "[urls]\n"
            "https://a.example/kan/1/\n"
            "\n"
            "https://b.example/kan/2/\n",
            encoding="utf-8")
        cfg = load_config(f)
        assert cfg["to"] == ["txt", "md"]
        assert cfg["client"] == "ios"
        assert cfg["concurrent_fragments"] == 5  # - 与 _ 两种写法
        assert cfg["sleep_requests"] == 0.5
        assert cfg["update"] is True
        assert "未知项" not in cfg
        assert cfg["urls"] == ["https://a.example/kan/1/", "https://b.example/kan/2/"]

    def test_bool_values(self, tmp_path):
        f = tmp_path / "c.conf"
        f.write_text("update = yes\nquiet = off\n", encoding="utf-8")
        cfg = load_config(f)
        assert cfg["update"] is True
        assert cfg["quiet"] is False

    def test_missing_file(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_config(tmp_path / "nope.conf")

    def test_invalid_value_skipped(self, tmp_path):
        f = tmp_path / "c.conf"
        f.write_text("retries = abc\nclient = chrome\n", encoding="utf-8")
        cfg = load_config(f)
        assert "retries" not in cfg
        assert cfg["client"] == "chrome"


class TestMergeParams:
    DEFAULTS = {"to": ["txt"], "client": "chrome", "output": "d/%(title)s.%(ext)s",
                "urls": [], "config_location": None}

    def test_config_wins_when_cli_default(self):
        cli = {"to": ["txt"], "client": "chrome", "output": "d/%(title)s.%(ext)s",
               "urls": [], "verbose": False}
        cfg = {"to": ["md"], "client": "ios"}
        merged = merge_params(cli, cfg, self.DEFAULTS)
        assert merged["to"] == ["md"]      # 命令行未显式指定 -> 配置生效
        assert merged["client"] == "ios"

    def test_cli_wins_when_explicit(self):
        cli = {"to": ["epub"], "client": "firefox", "urls": ["https://x/"]}
        cfg = {"to": ["md"], "client": "ios", "urls": ["https://y/"]}
        merged = merge_params(cli, cfg, self.DEFAULTS)
        assert merged["to"] == ["epub"]    # 命令行显式 -> 命令行生效
        assert merged["client"] == "firefox"
        assert merged["urls"] == ["https://x/", "https://y/"]  # CLI 优先，config 追加


class TestOutputFormats:
    def test_list_and_str(self):
        assert parse_output_formats("txt,md") == ["txt", "md"]
        assert parse_output_formats(["TXT", "epub"]) == ["txt", "epub"]

    def test_invalid(self):
        with pytest.raises(Exception):
            parse_output_formats("docx")


class TestRunReport:
    def _run_with_report(self, tmp_path, monkeypatch, results):
        """构造 BiqugeDL 并注入假的 process_url 结果验证报告。"""
        report = tmp_path / "report.json"
        dl = BiqugeDL({"write_report": str(report)})
        monkeypatch.setattr(dl, "process_url", lambda url: results[url])
        code = dl.run(list(results.keys()))
        return code, json.loads(report.read_text(encoding="utf-8"))

    def test_report_all_ok(self, tmp_path, monkeypatch):
        code, data = self._run_with_report(tmp_path, monkeypatch, {
            "u1": {"url": "u1", "ok": True, "title": "A", "chapters_total": 3,
                   "chapters_new": 3, "outputs": ["a.txt"], "missing": [],
                   "error": None, "skipped": False, "extractor": "generic"},
        })
        assert code == 0
        assert data["books_ok"] == 1 and data["books_failed"] == 0
        assert data["results"][0]["title"] == "A"

    def test_exit_codes(self, tmp_path, monkeypatch):
        ok = {"url": "u", "ok": True, "error": None}
        bad = {"url": "u", "ok": False, "error": "boom"}
        report = tmp_path / "r1.json"
        dl = BiqugeDL({"write_report": str(report)})
        monkeypatch.setattr(dl, "process_url", lambda u: ok if u == "a" else bad)
        # 部分失败 = 1
        assert dl.run(["a", "b"]) == 1
        # 全失败 = 2
        assert dl.run(["b", "b"]) == 2
        # 全成功 = 0
        assert dl.run(["a", "a"]) == 0


class TestBatchFile:
    def test_explicit_config_missing_is_error(self, tmp_path, capsys):
        """显式指定的配置文件不存在 -> 报错退出（默认配置文件则静默跳过）。"""
        with pytest.raises(SystemExit):
            main(["https://x/", "--config-location",
                  str(tmp_path / "none.conf")])

    def test_batch_content(self, tmp_path, monkeypatch):
        bf = tmp_path / "urls.txt"
        bf.write_text(
            "# 书单\nhttps://a.example/kan/1/\n\n"
            "  https://b.example/kan/2/  \n"
            "# https://c.example/kan/3/\n",
            encoding="utf-8")
        captured = {}
        monkeypatch.setattr(BiqugeDL, "run",
                            lambda self, urls: captured.update(urls=list(urls)) or 0)
        main(["-a", str(bf), "--to", "txt"])
        assert captured["urls"] == [
            "https://a.example/kan/1/", "https://b.example/kan/2/"]

    def test_no_urls_error(self, capsys):
        with pytest.raises(SystemExit):
            main([])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
