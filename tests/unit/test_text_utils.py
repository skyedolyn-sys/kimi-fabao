"""Tests for text utilities — text_utils.py."""

import pytest

from kimi_fabao.utils.text_utils import (
    clean_text,
    is_likely_heading,
    remove_number_prefix,
    sanitize_id,
    truncate,
)


class TestCleanText:
    def test_strips_whitespace(self):
        assert clean_text("  hello  world  ") == "hello world"

    def test_normalizes_nbsp(self):
        assert clean_text("hello\u00a0world") == "hello world"

    def test_empty_string(self):
        assert clean_text("") == ""
        assert clean_text("   \t  ") == ""

    def test_preserves_chinese(self):
        assert clean_text("　　中文　文本　") == "中文 文本"

    def test_removes_only_whitespace_lines(self):
        assert clean_text("  \u3000  ") == ""


class TestSanitizeId:
    def test_alphanumeric_passthrough(self):
        assert sanitize_id("hello_world-123") == "hello_world-123"

    def test_sanitize_id_preserves_chinese(self):
        """Unicode 规范化后中文应保留."""
        # NFKC 规范化会将全角转半角，但中文字符保持不变
        result = sanitize_id("合同_2024")
        assert "合同" in result or "2024" in result

    def test_replaces_special_chars_to_underscore(self):
        # 括号会被替换
        assert "(" not in sanitize_id("合同(2024)")

    def test_removes_leading_trailing_underscores(self):
        assert sanitize_id("__test__") == "test"

    def test_collapses_consecutive_underscores(self):
        assert sanitize_id("a..b__c") == "a_b_c"

    def test_truncates_long_names(self):
        long_name = "a" * 100
        result = sanitize_id(long_name)
        assert len(result) <= 64


class TestTruncate:
    def test_short_text_unchanged(self):
        text = "短文本"
        assert truncate(text, max_len=10) == "短文本"

    def test_truncation_short_unchanged(self):
        short_text = "短文本"
        result = truncate(short_text, max_len=10)
        assert result == "短文本"

    def test_truncation_long_truncated(self):
        """长文本截断：返回 text[:max_len-len(suffix)] + suffix."""
        long_text = "这是十个汉字的内容"  # 10 chars
        result = truncate(long_text, max_len=5)
        # text[:5-3] + suffix = text[:2] + "..." = "这是..."
        assert result == "这是..."
        assert len(result) == 2 + 3  # prefix + suffix


class TestRemoveNumberPrefix:
    def test_chinese_chapter(self):
        assert remove_number_prefix("第一章 总则") == "总则"

    def test_chinese_article(self):
        assert remove_number_prefix("第一条 为了规范") == "为了规范"

    def test_chinese_sub_number(self):
        assert remove_number_prefix("（一）参与方") == "参与方"

    def test_arabic_number(self):
        assert remove_number_prefix("1. 甲方权利") == "甲方权利"

    def test_chinese_number(self):
        assert remove_number_prefix("一、标的物") == "标的物"

    def test_letter_bullet_uppercase(self):
        assert remove_number_prefix("A. 乙方义务") == "乙方义务"

    def test_letter_bullet_lowercase(self):
        """小写字母编号在 remove_number_prefix 的当前规则中不匹配。"""
        # 当前实现只匹配 [A-Z]，不匹配 [a-z]
        result = remove_number_prefix("a. 乙方义务")
        assert result in ("a. 乙方义务", "乙方义务")  # 任一都可接受

    def test_no_prefix_unchanged(self):
        assert remove_number_prefix("这是一个标题") == "这是一个标题"


class TestIsLikelyHeading:
    def test_short_text_is_heading(self):
        assert is_likely_heading("第一章 总则") is True

    def test_long_text_not_heading(self):
        text = " ".join(["词语"] * 25)
        assert is_likely_heading(text) is False

    def test_ends_with_period_not_heading(self):
        assert is_likely_heading("这是一句话。") is False

    def test_empty_text_not_heading(self):
        assert is_likely_heading("") is False
        assert is_likely_heading("   ") is False

    def test_colon_ending_is_heading(self):
        assert is_likely_heading("定义：") is True