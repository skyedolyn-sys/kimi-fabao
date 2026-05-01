"""Tests for base extractor — base_extractor.py."""

import pytest

from kimi_fabao.core.models import Block, Document, VisualFeatures
from kimi_fabao.extractors.base_extractor import BaseExtractor


class ConcreteExtractor(BaseExtractor):
    """BaseExtractor 的最小实现用于测试."""

    name = "test_extractor"
    description = "test"

    def extract(self, document: Document):
        return []


class TestBaseExtractorStaticMethods:
    """测试 BaseExtractor 的静态工具方法."""

    def setup_method(self):
        self.extractor = ConcreteExtractor()

    def _block(
        self,
        level: int | None,
        text: str = "文本",
        page: int | None = 1,
    ) -> Block:
        return Block(
            id=f"b-{text}",
            text=text,
            raw_text=text,
            visual=VisualFeatures(page_number=page),
            inferred_level=level,
        )

    def test_filter_headings(self):
        blocks = [
            self._block(1, "标题1"),
            self._block(None, "正文"),
            self._block(2, "标题2"),
            self._block(None, "正文2"),
        ]
        headings = self.extractor.filter_headings(blocks)
        assert len(headings) == 2
        assert headings[0].text == "标题1"
        assert headings[1].text == "标题2"

    def test_filter_texts(self):
        blocks = [
            self._block(1, "标题"),
            self._block(None, "正文1"),
            self._block(None, "正文2"),
        ]
        texts = self.extractor.filter_texts(blocks)
        assert len(texts) == 2
        assert all(b.inferred_level is None for b in texts)

    def test_group_by_page(self):
        blocks = [
            self._block(None, "p1a", page=1),
            self._block(None, "p1b", page=1),
            self._block(None, "p2", page=2),
            self._block(None, "p3", page=3),
            self._block(None, "no-page", page=None),
        ]
        groups = self.extractor.group_by_page(blocks)
        assert len(groups[1]) == 2   # page 1 has 2 blocks
        assert len(groups[2]) == 1   # page 2 has 1 block
        assert len(groups[3]) == 1   # page 3 has 1 block
        assert len(groups[-1]) == 1  # None → -1 has 1 block

    def test_group_by_page_empty(self):
        groups = self.extractor.group_by_page([])
        assert groups == {}