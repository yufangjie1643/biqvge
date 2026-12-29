"""M5 多输出格式测试：txt/md/html/epub/info-json + 插件链。"""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from biqudl.postprocessor import get_postprocessors, write_info_json
from biqudl.postprocessor.epub import BuildEpub
from biqudl.postprocessor.html import MergeToHtml
from biqudl.postprocessor.markdown import MergeToMarkdown
from biqudl.postprocessor.merge import MergeToTxt

INFO = {
    "id": "94854", "title": "乱世书", "author": "姬叉",
    "description": '简介含"引号"与\\反斜杠', "cover": "",
}
CHAPTERS = [
    {"index": 1, "id": "850", "title": "第八百二十六章 神魂分离",
     "url": "https://x/850.html",
     "content": "第828章神魂分离\n\n事实证明并不是修行高了茶艺也高。\n\n    飘渺泡的茶不是那么回事。"},
    {"index": 2, "id": "851", "title": "第八百二十七章 因果不是乱断的",
     "url": "https://x/851.html",
     "content": "赵长河心中只有夜无名三个字。"},
]


class TestPluginChain:
    def test_chain_assembly(self):
        chain = get_postprocessors("txt,md,html,epub")
        assert [p.name for p in chain] == ["txt", "md", "html", "epub"]

    def test_chain_list_input(self):
        chain = get_postprocessors(["txt", "md"])
        assert [p.name for p in chain] == ["txt", "md"]

    def test_json_skipped_in_chain(self):
        chain = get_postprocessors(["txt", "json"])
        assert [p.name for p in chain] == ["txt"]

    def test_unknown_format(self):
        with pytest.raises(ValueError):
            get_postprocessors(["docx"])

    def test_empty_formats(self):
        with pytest.raises(ValueError):
            get_postprocessors([])


class TestTxt:
    def test_run_and_append(self, tmp_path):
        p = tmp_path / "book.txt"
        pp = MergeToTxt()
        pp.run(INFO, CHAPTERS, p)
        t = p.read_text(encoding="utf-8")
        assert "小说标题: 乱世书" in t
        assert "第八百二十六章 神魂分离" in t
        assert "第828章神魂分离" not in t, "重复标题行应剥离"
        pp.append(INFO, CHAPTERS, p)
        assert p.read_text(encoding="utf-8").count("第八百二十六章") == 2


class TestMarkdown:
    def test_front_matter(self, tmp_path):
        p = tmp_path / "book.md"
        MergeToMarkdown().run(INFO, CHAPTERS, p)
        t = p.read_text(encoding="utf-8")
        assert t.startswith("---\n")
        assert 'title: "乱世书"' in t
        assert 'author: "姬叉"' in t
        assert '\\"引号\\"' in t, "YAML 字符串需转义"
        assert "## 第八百二十六章 神魂分离" in t
        assert "第828章" not in t

    def test_append(self, tmp_path):
        p = tmp_path / "book.md"
        pp = MergeToMarkdown()
        pp.run(INFO, CHAPTERS[:1], p)
        pp.append(INFO, CHAPTERS[1:], p)
        t = p.read_text(encoding="utf-8")
        assert t.count("---\n") == 2  # front-matter 不重复
        assert "## 第八百二十七章" in t


class TestHtml:
    def test_structure(self, tmp_path):
        p = tmp_path / "book.html"
        MergeToHtml().run(INFO, CHAPTERS, p)
        t = p.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in t
        assert 'id="ch-0001"' in t and 'href="#ch-0001"' in t  # 目录跳转
        assert "prefers-color-scheme: dark" in t  # 深色模式
        assert "事实证明并不是修行高了茶艺也高。" in t
        assert "第828章" not in t

    def test_html_escaped(self, tmp_path):
        info = dict(INFO, title="<script>alert(1)</script>")
        p = tmp_path / "x.html"
        MergeToHtml().run(info, CHAPTERS[:1], p)
        t = p.read_text(encoding="utf-8")
        assert "<script>alert(1)</script>" not in t
        assert "<script>" in t


class TestEpub:
    def test_valid_epub_structure(self, tmp_path):
        """EPUB 核心结构（mimetype/container/OPF/nav）齐全可被阅读器打开。"""
        p = tmp_path / "book.epub"
        BuildEpub().run(INFO, CHAPTERS, p)
        assert p.exists() and p.stat().st_size > 0
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            assert "mimetype" in names
            assert "META-INF/container.xml" in names
            assert any(n.endswith(".opf") for n in names)
            assert any("nav" in n for n in names)
            # mimetype 必须是第一个且不压缩（EPUB 规范）
            assert z.infolist()[0].filename == "mimetype"
            assert z.infolist()[0].compress_type == zipfile.ZIP_STORED
            assert z.read("mimetype") == b"application/epub+zip"

    def test_metadata(self, tmp_path):
        p = tmp_path / "book.epub"
        BuildEpub().run(INFO, CHAPTERS, p)
        with zipfile.ZipFile(p) as z:
            opf = z.read([n for n in z.namelist() if n.endswith(".opf")][0]).decode()
        assert "乱世书" in opf
        assert "姬叉" in opf

    def test_whole_book_only(self):
        assert BuildEpub.whole_book_only
        assert not MergeToHtml.whole_book_only

    def test_markdown_supports_append_only_with_txt(self):
        assert MergeToTxt.supports_append
        assert MergeToMarkdown.supports_append
        assert not MergeToHtml.supports_append
        assert not BuildEpub.supports_append


class TestInfoJson:
    def test_write(self, tmp_path):
        p = tmp_path / "book.info.json"
        write_info_json(INFO, CHAPTERS, p)
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["title"] == "乱世书"
        assert len(data["chapters"]) == 2
        assert data["chapters"][0]["title"] == "第八百二十六章 神魂分离"
        assert "content" not in data["chapters"][0], "info-json 不含正文"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
