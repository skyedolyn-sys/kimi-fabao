"""Tests for core data models — models.py."""

import pytest
from pydantic import ValidationError

from kimi_fabao.core.models import (
    Block,
    BlockType,
    Document,
    Section,
    VisualFeatures,
)


class TestVisualFeatures:
    """VisualFeatures 创建和不可变行为."""

    def test_create_with_defaults(self):
        vf = VisualFeatures()
        assert vf.font_size is None
        assert vf.is_bold is False
        assert vf.indentation == 0.0
        assert vf.page_number is None

    def test_frozen_immutability(self):
        vf = VisualFeatures(font_size=12.0, is_bold=True)
        with pytest.raises(Exception):  # frozen=True raises TypeError
            vf.font_size = 14.0

    def test_with_visual_factory(self):
        """测试 VisualFeatures 在不同参数下的表现."""
        vf = VisualFeatures(
            font_name="Helvetica-Bold",
            font_size=14.0,
            is_bold=True,
            left=50.0,
            top=100.0,
            page_number=1,
        )
        assert vf.font_name == "Helvetica-Bold"
        assert vf.font_size == 14.0
        assert vf.is_bold is True
        assert vf.page_number == 1


class TestBlock:
    """Block 模型创建和不可变更新."""

    def test_create_text_block(self):
        block = Block(
            id="doc-b0000",
            text="这是一段正文。",
            raw_text="这是一段正文。",
        )
        assert block.block_type == BlockType.TEXT
        assert block.inferred_level is None
        assert block.heading_role is None

    def test_create_heading_block(self):
        block = Block(
            id="doc-b0001",
            block_type=BlockType.HEADING,
            text="第一章 总则",
            raw_text="第一章 总则",
            inferred_level=1,
        )
        assert block.block_type == BlockType.HEADING
        assert block.inferred_level == 1

    def test_block_immutable_update_level(self):
        original = Block(
            id="doc-b0000",
            text="标题",
            raw_text="标题",
            block_type=BlockType.TEXT,
        )
        updated = original.with_inferred_level(2)
        # Original unchanged
        assert original.inferred_level is None
        assert original.block_type == BlockType.TEXT
        # New block updated
        assert updated.inferred_level == 2
        assert updated.block_type == BlockType.HEADING
        assert updated.id == original.id
        assert updated.text == original.text

    def test_block_immutable_update_role(self):
        original = Block(
            id="doc-b0001",
            text="第一条",
            raw_text="第一条",
        )
        updated = original.with_heading_role("article")
        assert original.heading_role is None
        assert updated.heading_role == "article"

    def test_invalid_level_rejected(self):
        with pytest.raises(ValidationError):
            Block(id="x", text="t", inferred_level=0)  # < 1

        with pytest.raises(ValidationError):
            Block(id="x", text="t", inferred_level=11)  # > 10


class TestSection:
    """Section 模型和树构建."""

    def test_create_leaf_section(self):
        section = Section(
            id="s00001",
            level=1,
            heading="第一章 总则",
            role="chapter",
            content="为了规范...",
        )
        assert section.level == 1
        assert section.children == []

    def test_add_child_immutable(self):
        parent = Section(
            id="s00001",
            level=1,
            heading="第一章",
            role="chapter",
            content="",
        )
        child = Section(
            id="s00002",
            level=2,
            heading="第一条",
            role="article",
            content="为了规范...",
        )
        new_parent = parent.add_child(child)
        # Original unchanged
        assert parent.children == []
        # New parent has child
        assert len(new_parent.children) == 1
        assert new_parent.children[0].id == "s00002"

    def test_build_tree_structure(self):
        child = Section(id="s00002", level=2, heading="第一条", content="内容")
        parent = Section(
            id="s00001",
            level=1,
            heading="第一章",
            content="",
            children=[child],
        )
        tree = parent.build_tree()
        assert tree["id"] == "s00001"
        assert tree["level"] == 1
        assert len(tree["children"]) == 1
        assert tree["children"][0]["heading"] == "第一条"


class TestDocument:
    """Document 模型和统计."""

    def test_create_empty_document(self):
        doc = Document(id="test-doc")
        assert doc.block_count == 0
        assert doc.section_count == 0

    def test_block_count(self):
        doc = Document(
            id="test-doc",
            blocks=[
                Block(id="b0", text="a", raw_text="a"),
                Block(id="b1", text="b", raw_text="b"),
                Block(id="b2", text="c", raw_text="c"),
            ],
        )
        assert doc.block_count == 3

    def test_section_count_nested(self):
        """测试嵌套段落的计数."""
        grandchild = Section(id="s2", level=3, heading="g", content="")
        child = Section(
            id="s1",
            level=2,
            heading="c",
            content="",
            children=[grandchild],
        )
        root = Section(id="s0", level=1, heading="r", content="", children=[child])

        doc = Document(id="test-doc", sections=[root])
        assert doc.section_count == 3

    def test_build_tree_output(self):
        doc = Document(
            id="test-doc",
            source_type="pdf",
            metadata={"parser": "pdf_parser"},
        )
        tree = doc.build_tree()
        assert tree["id"] == "test-doc"
        assert tree["source_type"] == "pdf"
        assert "stats" in tree