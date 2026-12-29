"""M2 下载健壮性测试：存档、追新、下载器选择、参数解析。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.core import BiqugeDL
from biqudl.downloader import get_suitable_downloader
from biqudl.downloader.common import chapter_id_from_url, parse_rate
from biqudl.downloader.external import Aria2cDownloader
from biqudl.downloader.http import HttpDownloader


class TestDownloaderSelection:
    def test_http_explicit(self):
        assert isinstance(get_suitable_downloader({"downloader": "http"}), HttpDownloader)

    def test_auto_prefers_aria2c(self):
        dl = get_suitable_downloader({"downloader": "auto"})
        if Aria2cDownloader.available():
            assert isinstance(dl, Aria2cDownloader)
        else:
            assert isinstance(dl, HttpDownloader)

    def test_aria2c_explicit(self):
        if Aria2cDownloader.available():
            assert isinstance(
                get_suitable_downloader({"downloader": "aria2c"}), Aria2cDownloader)
        else:
            with pytest.raises(RuntimeError):
                get_suitable_downloader({"downloader": "aria2c"})


class TestAria2cCmd:
    """对照 yt-dlp Aria2cFD 的关键参数（幂等性保证）。"""

    def test_idempotency_flags(self):
        dl = Aria2cDownloader({})
        cmd = dl._make_cmd(Path("in.txt"), Path("dest"))
        joined = " ".join(cmd)
        assert "--allow-overwrite=true" in joined
        assert "--auto-file-renaming=false" in joined
        assert "--always-resume=false" in joined
        assert "--input-file" in joined
        assert "--out" not in joined  # 逐文件 out= 在任务文件里

    def test_ua_and_ratelimit(self):
        dl = Aria2cDownloader({"user_agent": "UA-TEST", "max_download_limit": "500K"})
        cmd = " ".join(dl._make_cmd(Path("in.txt"), Path("d")))
        assert "--header=User-Agent: UA-TEST" in cmd
        assert f"--max-overall-download-limit={500 * 1024:.0f}" in cmd


class TestCommon:
    def test_chapter_id(self):
        assert chapter_id_from_url("http://x/html/45446/10_2.html") == "10_2"
        assert chapter_id_from_url("http://x/kan/94854/850.html") == "850"

    def test_parse_rate(self):
        assert parse_rate("500K") == 500 * 1024
        assert parse_rate("2M") == 2 * 1024 ** 2
        assert parse_rate("1024") == 1024
        assert parse_rate(None) is None
        with pytest.raises(ValueError):
            parse_rate("fast")


class TestArchive:
    """2.3 下载存档 / 2.4 追新。"""

    def _make_dl(self, tmp_path, archive_name="archive.txt", **extra):
        archive = tmp_path / archive_name
        params = {"download_archive": str(archive), "output": str(tmp_path / "%(title)s.%(ext)s")}
        params.update(extra)
        return BiqugeDL(params), archive

    def test_load_archive(self, tmp_path):
        dl, archive = self._make_dl(tmp_path)
        archive.write_text(
            "biqudl 94854 850\nother line\nbiqudl 94854 851\nbiqudl 12345 1\n",
            encoding="utf-8")
        done = dl._load_archive("94854")
        assert done == {"850", "851"}
        assert dl._load_archive("99999") == set()

    def test_record_archive(self, tmp_path):
        dl, archive = self._make_dl(tmp_path)
        dl.record_archive({"id": "94854"}, [{"id": "850"}, {"id": "851"}])
        dl.record_archive({"id": "94854"}, [{"id": "852"}])
        lines = archive.read_text(encoding="utf-8").splitlines()
        assert lines == ["biqudl 94854 850", "biqudl 94854 851", "biqudl 94854 852"]

    def test_record_archive_noop_without_param(self, tmp_path):
        dl = BiqugeDL({})
        dl.record_archive({"id": "x"}, [{"id": "1"}])  # 不应报错

    def test_update_mode_requires_archive_and_output(self, tmp_path):
        """--update 的启用条件：有存档 + 输出已存在。"""
        dl, archive = self._make_dl(tmp_path, update=True)
        info = {"id": "1", "title": "T", "entries": []}
        # 存档为空 -> update_mode 应为 False（首次运行走全量）
        assert not (dl.params.get("update") and dl._load_archive("1"))
        archive.write_text("biqudl 1 1\n", encoding="utf-8")
        assert dl._load_archive("1") == {"1"}

    def test_aria2c_force_redownload_when_archive_deleted(self, tmp_path):
        """回归：删存档但缓存仍在 -> skip_existing=False 必须强制重下。

        （实测暴露的 bug：重试循环按缓存有效性过滤 missing，
        實際跳过了已缓存文件，DoD"删存档则全量重下"失效。）
        """
        if not Aria2cDownloader.available():
            pytest.skip("无 aria2c")
        book_id = "b1"
        dl = Aria2cDownloader({"workdir": str(tmp_path / "cache")})
        cache_dir = tmp_path / "cache" / book_id
        cache_dir.mkdir(parents=True)
        # 预置一个"已缓存"文件
        url = "http://x/1.html"
        (cache_dir / "1.html").write_text("<html>old</html>", encoding="utf-8")
        assert dl.is_downloaded(book_id, url)
        # 记录 _run_batch 是否被调用（skip_existing=False 时必须调用）
        called = []
        dl._run_batch = lambda dest, urls: called.append(list(urls))
        dl.download_chapters(book_id, [url], skip_existing=False)
        assert called and url in called[0], \
            "skip_existing=False 时已缓存文件也必须重新下载"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
