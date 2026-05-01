"""Tests for extractors — hybrid_extractor rule matching."""

import pytest

from kimi_fabao.core.models import Block, VisualFeatures
from kimi_fabao.extractors.hybrid_extractor import (
    HybridConfig,
    HybridExtractor,
    _has_number_pattern,
)


class TestHasNumberPattern:
    def test_chinese_chapter(self):
        assert _has_number_pattern("第一章 总则") is True

    def test_chinese_article(self):
        assert _has_number_pattern("第一条 为了规范") is True

    def test_arabic_number_with_dot(self):
        assert _has_number_pattern("1. 甲方权利") is True

    def test_chinese_parenthetical(self):
        assert _has_number_pattern("（一）参与方") is True

    def test_english_letter(self):
        assert _has_number_pattern("A. 定义") is True

    def test_parenthesized_english(self):
        assert _has_number_pattern("(a) 范围") is True

    def test_no_pattern(self):
        assert _has_number_pattern("这是一个普通的段落正文。") is False
        assert _has_number_pattern("") is False


class TestHybridExtractorRules:
    """测试混合提取器的规则匹配逻辑."""

    def _make_block(
        self,
        font_size: float | None = 10,
        is_bold: bool = False,
        inferred_level: int | None = None,
        text: str = "普通文本",
    ) -> Block:
        return Block(
            id="test-b0",
            text=text,
            raw_text=text,
            visual=VisualFeatures(font_size=font_size, is_bold=is_bold),
            inferred_level=inferred_level,
        )

    def test_word_style_heading_accepted(self):
        """Word 内置样式标记的标题应被规则直接采纳."""
        extractor = HybridExtractor()
        block = self._make_block(inferred_level=2, text="第一条")

        rule_result = extractor._apply_rules(block)
        assert rule_result is not None
        assert rule_result["action"] == "accept"
        assert rule_result["confidence"] == 0.95

    def test_large_font_accepted(self):
        """14pt 以上字体直接采纳."""
        extractor = HybridExtractor()
        block = self._make_block(font_size=14.5, text="第一章")

        rule_result = extractor._apply_rules(block)
        assert rule_result is not None
        assert rule_result["action"] == "accept"

    def test_numbered_pattern_accepted(self):
        """含编号模式的块采纳."""
        extractor = HybridExtractor()
        block = self._make_block(font_size=10, text="（一）参与方范围")

        rule_result = extractor._apply_rules(block)
        assert rule_result is not None
        assert rule_result["action"] == "accept"
        assert rule_result["confidence"] == 0.90

    def test_bold_short_text_deferred(self):
        """加粗短文本 → 中等置信度 → defer（送 LLM）."""
        extractor = HybridExtractor()
        block = self._make_block(
            font_size=10,
            is_bold=True,
            text="重要条款",  # <= 15 words
            inferred_level=None,
        )

        rule_result = extractor._apply_rules(block)
        assert rule_result is not None
        assert rule_result["action"] == "defer"
        assert rule_result["confidence"] == 0.60

    def test_normal_paragraph_deferred(self):
        """普通段落 → 无规则匹配 → defer."""
        extractor = HybridExtractor()
        block = self._make_block(
            font_size=10,
            is_bold=False,
            text="这是一段很长的普通正文，不应该被识别为标题。",
            inferred_level=None,
        )

        rule_result = extractor._apply_rules(block)
        assert rule_result is None  # No rule matched


class TestHybridExtractorExtract:
    """测试 extract 方法的流程."""

    def test_empty_blocks_returns_empty(self):
        from kimi_fabao.core.models import Document

        doc = Document(id="empty", blocks=[])
        extractor = HybridExtractor()
        sections = extractor.extract(doc)
        assert sections == []

    def test_all_accepted_blocks(self):
        """全部被规则采纳时，fallback_to_llm=False 不触发 LLM."""
        from kimi_fabao.core.models import Document

        blocks = [
            Block(
                id="b0",
                text="第一章 总则",
                raw_text="第一章 总则",
                visual=VisualFeatures(font_size=14, is_bold=True),
                inferred_level=1,
            ),
            Block(
                id="b1",
                text="第一条",
                raw_text="第一条",
                visual=VisualFeatures(font_size=12),
                inferred_level=2,
            ),
        ]
        doc = Document(id="test", blocks=blocks)

        # fallback_to_llm=False 且规则全部采纳 → 不调用 LLM
        config = HybridConfig(fallback_to_llm=False)
        extractor = HybridExtractor(config)
        sections = extractor.extract(doc)

        assert len(sections) == 2
        assert sections[0].heading == "第一章 总则"
        assert sections[1].heading == "第一条"