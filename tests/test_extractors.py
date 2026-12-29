"""提取器回归测试框架（4.7）：每站 fixture + 期望信息字典 + 注册表优先级。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.extractor import (gen_extractor_classes, get_extractor_for,
                              register_extractor)
from biqudl.extractor.bceacc import BceaCcIE
from biqudl.extractor.bie5 import Bie5IE
from biqudl.extractor.common import NovelInfoExtractor
from biqudl.extractor.generic import GenericNovelIE

ROOT = Path(__file__).resolve().parent.parent
BCEA_TOC = ROOT / "temp.html"
BCEA_CH = ROOT / "downloaded_html_20250524_225207"
BIE5_CH = ROOT / "downloaded_html"

needs_data = pytest.mark.skipif(
    not BCEA_TOC.exists(), reason="缺少真实站点存档数据")


class TestRegistry:
    """4.2 的核心约定：新提取器放入目录即注册，Generic 永远垫底。"""

    def test_ordering(self):
        classes = gen_extractor_classes()
        assert classes[-1] is GenericNovelIE, "Generic 必须排最后"
        assert BceaCcIE in classes and Bie5IE in classes

    def test_specific_beats_generic(self):
        assert get_extractor_for("https://www.bcea.cc/kan/94854/") is BceaCcIE
        assert get_extractor_for(
            "https://0a6ca3388eefac0c.bie5.cc/html/45446/") is Bie5IE

    def test_generic_fallback(self):
        assert get_extractor_for("https://unknown-site.example/book/1/") is GenericNovelIE

    def test_mirror_subdomains(self):
        """镜像子域多变：任意 xxx.bie5.cc 都应命中 bie5 提取器。"""
        for u in ["https://a1.bie5.cc/html/1/", "https://zz9.bie5.cc/html/2/"]:
            assert get_extractor_for(u) is Bie5IE, u

    def test_register_new_extractor(self):
        """4.2 DoD：写个新提取器注册即生效（装饰器插入 Generic 前）。"""

        @register_extractor
        class _DemoIE(NovelInfoExtractor):
            IE_NAME = "demo"
            _VALID_URL = r"^https?://demo\.example/"

        try:
            classes = gen_extractor_classes()
            idx_demo = classes.index(_DemoIE)
            idx_generic = classes.index(GenericNovelIE)
            assert idx_demo < idx_generic
            assert get_extractor_for("https://demo.example/x") is _DemoIE
        finally:
            import biqudl.extractor as ex
            ex._EXTRACTOR_CLASSES.remove(_DemoIE)

    def test_uniqueness(self):
        names = [c.IE_NAME for c in gen_extractor_classes()]
        assert len(names) == len(set(names)), "IE_NAME 必须唯一"


class TestUrlPatterns:
    def test_valid_url_coverage(self):
        assert BceaCcIE.suitable("https://www.bcea.cc/kan/94854/")
        assert BceaCcIE.suitable("https://bcea.cc/kan/94854/129.html")
        assert not BceaCcIE.suitable("https://www.bcea.cc/xuanhuan/")
        assert Bie5IE.suitable("https://x.bie5.cc/html/45446/10.html")
        assert not Bie5IE.suitable("https://x.bie5.cc/kan/1/")
        # Generic 不抢专用站
        assert GenericNovelIE.suitable("https://anything/")


@needs_data
class TestSiteExtractorsReal:
    """用真实存档页验证专用提取器（bcea.cc / bie5.cc 已关站）。"""

    def test_bceacc_meta_and_toc(self):
        html = BCEA_TOC.read_text(encoding="utf-8")
        ie = BceaCcIE(fetcher=lambda u: html)
        info = ie.extract("https://www.bcea.cc/kan/94854/")
        assert info["title"] == "乱世书"
        assert info["author"] == "姬叉"
        assert info["id"] == "94854"
        assert len(info["entries"]) == 951
        assert info["entries"][0]["title"] == "第一章 梦"
        assert info["extractor"] == "bceacc"

    def test_bceacc_chapter_title_template(self):
        """bcea 标题模板：章名_书名_分类_站点。"""
        html = (BCEA_CH / "850.html").read_text(encoding="utf-8")
        ie = BceaCcIE()
        page = ie.parse_chapter_page(html, "https://www.bcea.cc/kan/94854/850.html")
        assert page["title"] == "第八百二十六章 神魂分离"
        assert page["next_href"] == "https://www.bcea.cc/kan/94854/851.html"

    def test_bie5_chapter_title_template(self):
        """bie5 标题模板：书名-章名-站点。"""
        html = (BIE5_CH / "10.html").read_text(encoding="utf-8")
        ie = Bie5IE()
        page = ie.parse_chapter_page(html, "https://x.bie5.cc/html/45446/10.html")
        assert page["title"] == "第九章 因果"
        # 子分页指向（旧工具在此截断）
        assert page["next_href"] == "https://x.bie5.cc/html/45446/10_2.html"

    def test_content_div_scoring(self):
        """打分表收敛后仍应命中 #chaptercontent。"""
        for path, cls in [(BCEA_CH / "850.html", BceaCcIE),
                          (BIE5_CH / "10.html", Bie5IE)]:
            html = path.read_text(encoding="utf-8")
            m = cls._best_content_div(html)
            assert m is not None, path
            assert "chaptercontent" in m.group(0)


class TestHooksOverridable:
    """4.4 DoD：新站只覆盖钩子不复制代码。"""

    def test_hook_override(self):
        class MyIE(GenericNovelIE):
            IE_NAME = "my"
            META_TITLE_KEYS = ["custom:title"]
            CONTENT_CANDIDATES = [("id", "mycontent")]

        html = ('<html><head><meta property="custom:title" content="自定义书"/>'
                '</head><body><div id="mycontent">正文</div>'
                '<div id="chaptercontent">不该被选中</div></body></html>')
        ie = MyIE(fetcher=lambda u: html)
        meta = ie._extract_meta(html)
        assert meta["title"] == "自定义书"
        m = ie._best_content_div(html)
        assert 'id="mycontent"' in m.group(0)

    def test_default_hooks_unchanged(self):
        assert ("id", "chaptercontent") in GenericNovelIE.CONTENT_CANDIDATES
        assert GenericNovelIE.CHAPTER_HREF_RE.match("http://x/1.html")
        assert not GenericNovelIE.CHAPTER_HREF_RE.match("http://x/1_2.html")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
