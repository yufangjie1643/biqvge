"""回归测试：用真实站点存档页（bcea.cc / bie5.cc 已关站）固化解析行为。

数据来源：旧项目下载的真实页面（D:\\Code\\biqvge\\downloaded_html*）
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.extractor.generic import GenericNovelIE
from biqudl.postprocessor.adfilter import AdFilter
from biqudl.core import BiqugeDL, parse_chapter_ranges
from biqudl.postprocessor.merge import MergeToTxt, format_output_path

ROOT = Path(__file__).resolve().parent.parent
BCEA_TOC = ROOT / "temp.html"                       # 乱世书目录页（真实）
BCEA_CH = ROOT / "downloaded_html_20250524_225207"  # 乱世书章节页（真实）
BIE5_CH = ROOT / "downloaded_html"                  # 十方乾坤章节页（真实）

pytestmark = pytest.mark.skipif(
    not BCEA_TOC.exists(), reason="缺少真实站点存档数据"
)

ie = GenericNovelIE()


class TestBceaRealPages:
    """bcea.cc 真实页面（站已关，存档为实测基准）。"""

    def test_toc_extraction(self):
        html = BCEA_TOC.read_text(encoding="utf-8")
        base = ie._book_base("https://www.bcea.cc/kan/94854/")
        entries = ie._extract_toc(html, "https://www.bcea.cc/kan/94854/", base)
        assert len(entries) == 951, "目录应含 951 章"
        assert entries[0]["title"] == "第一章 梦"
        assert entries[0]["url"] == "https://www.bcea.cc/kan/94854/1.html"
        assert entries[-1]["title"] == "后记"
        assert entries[-1]["id"] == "951"
        # 索引连续
        assert [e["index"] for e in entries] == list(range(1, 952))

    def test_meta_extraction(self):
        html = BCEA_TOC.read_text(encoding="utf-8")
        assert ie._html_search_meta("og:novel:book_name", html) == "乱世书"
        assert ie._html_search_meta("og:novel:author", html) == "姬叉"

    def test_chapter_content_and_ads(self):
        html = (BCEA_CH / "850.html").read_text(encoding="utf-8")
        page = ie.parse_chapter_page(html, "https://www.bcea.cc/kan/94854/850.html")
        ad = AdFilter()
        clean = ad.run(page["content"])
        assert "神魂分离" in clean or "赵长河" in clean
        # 广告全部过滤
        for bad in ["请收藏", "温馨提示", "手机版", "点此报错", "pt393"]:
            assert bad not in clean, f"广告残留: {bad}"
        assert len(clean) > 2000, "正文不应被过度截断"

    def test_next_href_same_chapter(self):
        html = (BCEA_CH / "850.html").read_text(encoding="utf-8")
        page = ie.parse_chapter_page(html, "https://www.bcea.cc/kan/94854/850.html")
        # bcea 章节无子分页，下一章是 851
        assert page["next_href"] == "https://www.bcea.cc/kan/94854/851.html"


class TestBie5RealPages:
    """bie5.cc 真实页面：章节有子分页（N_M.html），旧工具在此截断。"""

    def test_title_parsing(self):
        html = (BIE5_CH / "10.html").read_text(encoding="utf-8")
        page = ie.parse_chapter_page(html, "https://x/html/45446/10.html")
        assert page["title"] == "第九章 因果"

    def test_next_href_is_subpage(self):
        html = (BIE5_CH / "10.html").read_text(encoding="utf-8")
        page = ie.parse_chapter_page(html, "https://x/html/45446/10.html")
        # 真实站点：第一页的"下一章"指向同章子分页 10_2.html
        assert page["next_href"] == "https://x/html/45446/10_2.html"

    def test_subpage_detection(self):
        from biqudl.core import BiqugeDL
        mains = {"https://x/html/45446/10.html": "a"}
        assert BiqugeDL._same_chapter_subpage("https://x/html/45446/10_2.html", mains)
        assert not BiqugeDL._same_chapter_subpage("https://x/html/45446/11.html", mains)
        assert not BiqugeDL._same_chapter_subpage("https://x/html/45446/11_2.html", mains)

    def test_content_no_ads(self):
        html = (BIE5_CH / "10.html").read_text(encoding="utf-8")
        page = ie.parse_chapter_page(html, "https://x/html/45446/10.html")
        clean = AdFilter().run(page["content"])
        assert "请收藏" not in clean and "温馨提示" not in clean
        assert "亦还真" in clean


class TestPipelineUnits:
    def test_chapter_ranges(self):
        assert parse_chapter_ranges("1-100,200-") == [(1, 100), (200, None)]
        assert parse_chapter_ranges("5") == [(5, 5)]
        assert parse_chapter_ranges("-10") == [(1, 10)]
        with pytest.raises(ValueError):
            parse_chapter_ranges("abc")

    def test_output_template(self):
        info = {"title": "乱世书", "id": "94854", "author": "姬叉"}
        p = format_output_path("out/%(title)s.%(ext)s", info, "txt")
        assert str(p).endswith("乱世书.txt")
        p = format_output_path(
            "out/%(title)s/%(chapter_index)04d-%(chapter_title)s.%(ext)s",
            info, "txt", {"index": 7, "title": "第七章"})
        assert "0007-第七章.txt" in str(p)

    def test_leading_heading_strip(self):
        ch = {"title": "第八百二十六章 神魂分离",
              "content": "第828章神魂分离\n\n正文内容"}
        out = MergeToTxt._strip_leading_heading(ch)
        assert out == "正文内容"

    def test_empty_content_reported_missing(self, tmp_path):
        """回归：空正文（停放页/反爬页）必须报缺失，不能假装成功。"""
        ie = GenericNovelIE()
        dl = BiqugeDL({"output": str(tmp_path / "out.txt")})
        dl._ie = ie
        # 章节文件存在但解析出空正文（页面结构变了/错误页）
        p = tmp_path / "1.html"
        p.write_text("<html><body><div id='chaptercontent'></div></body></html>",
                     encoding="utf-8")
        files = {"https://x/1.html": p}
        with pytest.raises(RuntimeError):
            dl.postprocess({"title": "T"}, [
                {"index": 1, "title": "第一章", "url": "https://x/1.html"}], files)

    def test_subpage_merge_content(self):
        """子分页合并完整性：_chapter_files 收集主页面+子分页并排序。"""
        from biqudl.core import BiqugeDL
        dl = BiqugeDL({})
        # 自包含：tmp 目录构造分页文件，不依赖夹具产物
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            files = {}
            for f in ["10.html", "10_2.html", "10_3.html", "11.html"]:
                p = base / f
                p.write_text("<html></html>", encoding="utf-8")
                files[f"https://x/html/45446/{f}"] = p
            paths = dl._chapter_files("https://x/html/45446/10.html", files)
            assert [p.name for p in paths] == ["10.html", "10_2.html", "10_3.html"]
            paths11 = dl._chapter_files("https://x/html/45446/11.html", files)
            assert [p.name for p in paths11] == ["11.html"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
