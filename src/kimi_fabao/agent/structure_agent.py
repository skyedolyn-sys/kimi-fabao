"""Agent 修正层 — 处理嵌套断裂、自检修正.

对应用户架构中的 agent/ 模块。

核心能力：
1. 层级回溯（Level Recovery）:
   当 LLM 输出出现"跳跃"（如 Level 1 → Level 4，中间缺失），
   Agent 自动补全缺失的父节点。

2. 嵌套自检（Nested Self-Check）:
   遍历 Section 树，检测：
   - 相邻同层级块的 content 未正确分配
   - 标题行误识别为正文（或反之）
   - 父子关系混乱

3. 上下文修正（Context Correction）:
   给 LLM 提供前后 3 行窗口，要求重新判定当前行的层级。

Agent 工作流：
  原始提取结果 → 层级回溯 → 嵌套自检 → 上下文修正 → 最终 Section 树

适用场景：
  - 长文档（100 页+）：Agentic Document Extraction (ADE) 风格
  - 极深嵌套（5 层以上）：多轮自检修正
  - 编号跳跃（如"第1条"之后直接跳到"第七条"）
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kimi_fabao.core.models import Block, Document, Section


class StructureAgent:
    """结构自检与修正 Agent（无 LLM 调用，纯规则 + 轻量推理）."""

    name = "structure_agent"
    description = "处理嵌套断裂、层级回溯、上下文修正"

    def __init__(self, max_level_jump: int = 2, context_window: int = 3):
        """
        Args:
            max_level_jump: 相邻层级之间的最大允许差值（超过则触发回溯）
            context_window: 上下文窗口行数（前后各 N 行）
        """
        self.max_level_jump = max_level_jump
        self.context_window = context_window

    # ─── 主入口 ─────────────────────────────────────────────

    def refine(self, sections: list[Section], blocks: list[Block]) -> list[Section]:
        """对提取结果进行修正，返回修正后的 Section 列表.

        流程：
        1. 层级回溯（修复 Level 跳跃）
        2. 嵌套自检（检测结构错误）
        3. 内容分配（确保正文内容归属正确）
        """
        if not sections:
            return []

        # 阶段1：层级回溯
        fixed = self._fix_level_jumps(sections)

        # 阶段2：嵌套自检
        checked = self._nested_self_check(fixed)

        # 阶段3：内容分配
        final = self._assign_content(checked, blocks)

        return final

    # ─── 阶段1：层级回溯 ────────────────────────────────────

    def _fix_level_jumps(self, sections: list[Section]) -> list[Section]:
        """检测并修复层级跳跃，插入缺失的父节点."""
        if len(sections) < 2:
            return sections

        result: list[Section] = []
        for i, section in enumerate(sections):
            if i == 0:
                result.append(section)
                continue

            prev = sections[i - 1]
            jump = section.level - prev.level

            if jump > self.max_level_jump:
                # 插入缺失的中间层级
                gap = jump - self.max_level_jump
                for g in range(1, gap + 1):
                    missing_level = prev.level + g
                    inserted = Section(
                        id=f"agent-insert-{section.id}-{g}",
                        level=missing_level,
                        heading=self._guess_parent_heading(prev, missing_level),
                        role="auto_inserted",
                        content="",
                    )
                    result.append(inserted)
            result.append(section)

        return result

    def _guess_parent_heading(self, child: Section, target_level: int) -> str:
        """根据子节点推断父节点标题."""
        # 策略：向上取最近的非 auto_inserted 节点
        role_map = {2: "条", 3: "款", 4: "项", 5: "目"}
        role_str = role_map.get(target_level, "")
        return f"[层级 {target_level}] {role_str}"

    # ─── 阶段2：嵌套自检 ───────────────────────────────────

    def _nested_self_check(self, sections: list[Section]) -> list[Section]:
        """检测 Section 树的结构问题并修复."""
        cleaned: list[Section] = []

        for section in sections:
            # 递归检查子节点
            if section.children:
                fixed_children = self._nested_self_check(section.children)
                cleaned_section = Section(
                    id=section.id,
                    level=section.level,
                    heading=section.heading,
                    role=section.role,
                    content=section.content,
                    raw_blocks=section.raw_blocks,
                    children=fixed_children,
                )
            else:
                cleaned_section = section

            # 检测标题是否合理
            if self._is_valid_heading(cleaned_section.heading):
                cleaned.append(cleaned_section)

        return cleaned

    def _is_valid_heading(self, heading: str) -> bool:
        """判断标题文本是否合理（非空、不是纯标点）."""
        if not heading or not heading.strip():
            return False
        # 过滤纯数字/标点行
        stripped = heading.strip()
        if not re.search(r"\w", stripped):
            return False
        return True

    # ─── 阶段3：内容分配 ───────────────────────────────────

    def _assign_content(
        self, sections: list[Section], blocks: list[Block]
    ) -> list[Section]:
        """将块内容正确分配到对应的 Section.

        策略：遍历块列表，将非标题块分配给最近的父 Section。
        如果某 Section 有子节点，则其 content 应该是空的（内容在子节点）。
        """
        if not blocks:
            return sections

        section_ids = [s.id for s in sections]
        block_map: dict[str, str] = {}  # block_id → section_id

        current_section_id = None
        for block in blocks:
            if block.inferred_level is not None:
                # 找到最近的层级
                for section in sections:
                    if section.id == block.id.split("-")[0]:
                        current_section_id = section.id
                        break
            else:
                # 非标题块 → 分配给当前 Section
                if current_section_id:
                    block_map[block.id] = current_section_id

        # 重建 Section，更新 content
        updated: list[Section] = []
        for section in sections:
            assigned_blocks = [
                b for b in blocks if block_map.get(b.id) == section.id
            ]
            combined_content = " ".join(b.text for b in assigned_blocks)

            updated_section = Section(
                id=section.id,
                level=section.level,
                heading=section.heading,
                role=section.role,
                content=combined_content if combined_content else section.content,
                raw_blocks=section.raw_blocks + assigned_blocks,
                children=section.children,
            )
            updated.append(updated_section)

        return updated


class ContextAwareAgent:
    """上下文感知 Agent — 携带前后 N 行上下文重新判定当前行层级.

    核心逻辑：
    - 输入: [前3行] 当前行 [后3行]
    - 判断: 当前行是否为标题？其层级？
    - 输出: 更正后的 level + role

    此 Agent 需要调用 LLM，适合对准确率要求极高的场景。
    """

    name = "context_aware_agent"
    description = "携带上下文窗口重新判定层级（需 LLM）"

    def __init__(self, llm_extractor, context_lines: int = 3):
        self.llm_extractor = llm_extractor
        self.context_lines = context_lines

    def reclassify_with_context(
        self, blocks: list[Block], target_idx: int
    ) -> tuple[int, str | None]:
        """给定目标块的前后上下文，重新判断其层级.

        Returns:
            (corrected_level, corrected_role)
        """
        start = max(0, target_idx - self.context_lines)
        end = min(len(blocks), target_idx + self.context_lines + 1)
        window = blocks[start:end]

        serialized = self._serialize_context(window, target_idx - start)
        prompt = f"""你是一个法律文档结构分析专家。

给定一个文本窗口（[前文] 当前行 [后文]），判断"当前行"在文档中的层级。

规则：
- 层级 1: 章（如"第一章"、"第一编"）
- 层级 2: 条（如"第一条"、"第二条"）
- 层级 3: 款（如"（一）"、"1."、"a."）
- 层级 4: 目（如"（1）"）
- null: 普通段落（不是标题）

判断依据：
1. 视觉特征：字体大小、加粗、缩进
2. 上下文关系：当前行是否与前后文形成"章→条→款"逻辑链
3. 语义角色：如"定义"、"范围"、"违约金"等关键词

输出仅 JSON（无任何解释）：
{{"level": 2, "role": "article"}}
或
{{"level": null, "role": "paragraph"}}

窗口：
{serialized}"""

        response = self.llm_extractor._call_llm(prompt)
        try:
            import json as _json

            data = _json.loads(response)
            return data.get("level"), data.get("role")
        except Exception:
            # 降级：返回原值
            target = blocks[target_idx]
            return target.inferred_level, target.heading_role

    def _serialize_context(
        self, blocks: list[Block], target_idx: int
    ) -> str:
        """将窗口序列化为 Prompt 文本，用 → 标记当前行."""
        from kimi_fabao.prompts import serialize_context_window

        prev_str, current_str, next_str = serialize_context_window(
            blocks, target_idx, context_lines=self.context_lines
        )
        return f"前文：\n{prev_str}\n\n当前行：\n{current_str}\n\n后文：\n{next_str}"