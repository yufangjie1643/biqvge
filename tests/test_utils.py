"""utils 单元测试：文件名清洗、编码检测。"""

import pytest

from biqudl.utils import detect_encoding, sanitize_filename


class TestSanitizeFilename:
    def test_removes_illegal_chars(self):
        assert sanitize_filename('a<b>c:d"e/f\\g|h?i*j') == "a_b_c_d_e_f_g_h_i_j"

    def test_keeps_chinese(self):
        assert sanitize_filename("乱世书 第一章") == "乱世书 第一章"

    def test_strips_trailing_dots_spaces(self):
        assert sanitize_filename("  chapter 1.  ") == "chapter 1"

    def test_reserved_name(self):
        assert sanitize_filename("CON") == "_CON"
        assert sanitize_filename("com1.txt") == "_com1.txt"

    def test_empty_falls_back(self):
        assert sanitize_filename("???") == "___" or sanitize_filename("   ") == "untitled"
        assert sanitize_filename("") == "untitled"

    def test_max_length(self):
        assert len(sanitize_filename("长" * 500)) <= 150


class TestDetectEncoding:
    def test_utf8(self):
        raw = "择日飞升：许应捉到一条不一样的蛇。".encode("utf-8")
        assert detect_encoding(raw) in ("utf-8", "utf-8-sig")

    def test_gbk(self):
        raw = "择日飞升：许应捉到一条不一样的蛇。".encode("gbk")
        assert detect_encoding(raw) in ("gbk", "gb2312", "gb18030")

    def test_utf8_bom(self):
        raw = "择日飞升".encode("utf-8-sig")
        assert detect_encoding(raw) == "utf-8-sig"

    def test_meta_charset_wins(self):
        """4.5：meta charset 声明优先于 chardet 猜测。"""
        html = ('<html><head><meta charset="gbk"></head><body>'
                + "第十章 乱世书中翻一页" * 5 + "</body></html>")
        raw = html.encode("gbk")
        assert detect_encoding(raw) in ("gbk", "gb18030")

    def test_meta_charset_in_content_type(self):
        html = ('<html><head><meta http-equiv="Content-Type" content="text/html; '
                'charset=big5"></head><body>' + "繁體測試內容" * 5 + "</body></html>")
        raw = html.encode("big5")
        assert detect_encoding(raw) in ("big5", "big5hkscs")

    def test_roundtrip_decode(self):
        for enc in ("utf-8", "gbk"):
            text = "第三百二十章 乱世书（测试）"
            raw = text.encode(enc)
            assert raw.decode(detect_encoding(raw)) == text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
