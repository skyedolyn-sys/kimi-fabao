"""Tests for prompt building — prompts/__init__.py."""

import pytest

from kimi_fabao.core.models import Block, VisualFeatures, RevisionInfo
from kimi_fabao.prompts import (
    build_context_reclassify_prompt,
    build_risk_detection_prompt,
    build_section_prompt,
    serialize_blocks,
    serialize_context_window,
    FEW_SHOT_EXAMPLES,
)


def make_block(
    text: str,
    font_size: float = 10.0,
    is_bold: bool = False,
    indentation: float = 0.0,
    block_id: str = "test-b0",
) -> Block:
    return Block(
        id=block_id,
        text=text,
        raw_text=text,
        deleted_text="",
        visual=VisualFeatures(
            font_size=font_size,
            is_bold=is_bold,
            indentation=indentation,
            source_index=0,
        ),
        revision=RevisionInfo(),
    )


class TestSerializeBlocks:
    """serialize_blocks — 将 Block 列表格式化为 Prompt 文本."""

    def test_serializes_with_visual_features(self):
        blocks = [
            make_block("第一章 总则", font_size=14.0, is_bold=True, block_id="t-b0"),
            make_block("普通正文内容", block_id="t-b1"),
            make_block("（一）参与方", font_size=11.0, indentation=20.0, block_id="t-b2"),
        ]
        result = serialize_blocks(blocks)
        assert "[0]" in result
        assert "第一章 总则" in result
        assert "★" in result
        assert "14.0pt" in result
        assert "普通正文内容" in result
        assert "20.0pt" in result

    def test_revision_inserted_flag(self):
        block = make_block("新增的条款内容", block_id="t-b0")
        block = Block(
            id=block.id,
            text=block.text,
            raw_text=block.raw_text,
            deleted_text=block.deleted_text,
            visual=block.visual,
            revision=RevisionInfo(
                status="inserted",
                author="张三",
                revision_date="2024-01-15",
            ),
        )
        result = serialize_blocks([block])
        assert "INSERTED" in result
        assert "张三" in result
        assert "2024-01-15" in result

    def test_revision_deleted_flag_with_deleted_text(self):
        block = make_block("", block_id="t-b0")
        block = Block(
            id=block.id,
            text="",  # 显示文本为空
            raw_text="",
            deleted_text="原来的标题文本",
            visual=block.visual,
            revision=RevisionInfo(status="deleted", author="李四"),
        )
        result = serialize_blocks([block])
        assert "DELETED" in result
        assert "原来的标题文本" in result
        assert "李四" in result

    def test_excludes_revision_when_disabled(self):
        block = make_block("普通文本", is_bold=True, block_id="t-b0")
        result = serialize_blocks([block], include_revision=False)
        assert "★" in result  # 视觉特征（加粗标记）仍在
        assert "REVISION" not in result  # 修订标记被省略


class TestBuildSectionPrompt:
    """build_section_prompt — 构建层级识别 Prompt."""

    def test_prompt_contains_blocks(self):
        blocks = [make_block("第一章 总则", font_size=14.0, block_id="t-b0")]
        serialized = serialize_blocks(blocks)
        system, user = build_section_prompt(
            serialized,
            window_idx=1,
            total_windows=1,
            has_revisions=False,
            few_shot=False,
        )

        assert "第一章 总则" in user
        assert "14.0pt" in user
        assert "文档窗口 1" in user
        assert "层级" in system
        assert "风险标签" in system

    def test_revision_aware_system_prompt(self):
        """修订文档使用不同的 System Prompt."""
        blocks = [make_block("新增章节", block_id="t-b0")]
        serialized = serialize_blocks(blocks, include_revision=True)
        system, user = build_section_prompt(
            serialized,
            window_idx=1,
            total_windows=1,
            has_revisions=True,
            few_shot=False,
        )
        assert "修订" in system
        assert "w:ins" in system or "追踪修订" in system

    def test_few_shot_adds_examples(self):
        blocks = [make_block("测试", block_id="t-b0")]
        system, user = build_section_prompt(
            serialize_blocks(blocks),
            window_idx=1,
            total_windows=1,
            few_shot=True,
        )
        assert "示例" in system

    def test_total_windows_in_user_prompt(self):
        blocks = [make_block("条款", block_id="t-b0")]
        serialized = serialize_blocks(blocks)
        _, user = build_section_prompt(
            serialized, window_idx=2, total_windows=5, few_shot=False
        )
        assert "文档窗口 2" in user
        assert "共 5 个窗口" in user


class TestBuildRiskDetectionPrompt:
    """build_risk_detection_prompt — 风险标签检测 Prompt."""

    def test_prompt_contains_risk_definitions(self):
        blocks = [make_block("违约金条款内容", block_id="t-b0")]
        system, user = build_risk_detection_prompt(serialize_blocks(blocks))
        assert "liquidated_damages" in system
        assert "penalty" in system
        assert "non_compete" in system


class TestBuildContextReclassifyPrompt:
    """build_context_reclassify_prompt — 上下文重判 Prompt."""

    def test_prompt_contains_context_markers(self):
        system, user = build_context_reclassify_prompt(
            prev_lines="前一条款内容",
            current_line="第一条 定义",
            next_lines="第二条 范围",
        )
        assert "前一条款内容" in user
        assert "第一条 定义" in user
        assert "第二条 范围" in user
        assert "前文" in user
        assert "后文" in user


class TestSerializeContextWindow:
    """serialize_context_window — 序列化带标记的上下文窗口."""

    def test_current_line_marked(self):
        blocks = [
            make_block("前文第一行", block_id="t-b0"),
            make_block("前文第二行", block_id="t-b1"),
            make_block("当前行内容", block_id="t-b2"),
            make_block("后文第一行", block_id="t-b3"),
        ]
        prev, current, nxt = serialize_context_window(blocks, target_idx=2, context_lines=2)

        assert "→" in current
        assert "当前行内容" in current
        assert prev != "（无前文）"
        assert nxt != "（无后文）"

    def test_edge_at_start(self):
        blocks = [
            make_block("第一行", block_id="t-b0"),
            make_block("第二行", block_id="t-b1"),
        ]
        prev, current, nxt = serialize_context_window(blocks, target_idx=0, context_lines=2)
        assert "第一行" in current
        assert "→" in current
        assert prev == "（无前文）"

    def test_edge_at_end(self):
        blocks = [
            make_block("第一行", block_id="t-b0"),
            make_block("最后一行", block_id="t-b1"),
        ]
        prev, current, nxt = serialize_context_window(blocks, target_idx=1, context_lines=2)
        assert "最后一行" in current
        assert nxt == "（无后文）"


class TestFewShotExamples:
    """Few-shot 示例库."""

    def test_examples_loaded(self):
        assert len(FEW_SHOT_EXAMPLES) >= 2

    def test_standard_contract_example(self):
        example = next((e for e in FEW_SHOT_EXAMPLES if "标准合同" in e["name"]), None)
        assert example is not None
        assert "output" in example
        output = example["output"]
        assert "level" in output
        assert "risk_tags" in output

    def test_risk_example_has_risk_tags(self):
        example = next((e for e in FEW_SHOT_EXAMPLES if "风险" in e["name"]), None)
        assert example is not None
        output = json.loads(example["output"])
        sections = output["sections"]
        # 至少有一个 section 含风险标签
        has_risk = any(s.get("risk_tags") for s in sections)
        assert has_risk, "风险示例应含风险标签"

    def test_revision_example_has_revision_notes(self):
        example = next((e for e in FEW_SHOT_EXAMPLES if "修订" in e["name"]), None)
        assert example is not None
        output = json.loads(example["output"])
        sections = output["sections"]
        has_notes = any(s.get("notes") for s in sections)
        assert has_notes, "修订示例应在 notes 中说明修订状态"


import json  # 用于上面的 JSON 解析测试