"""LLM 驱动的结构提取器 — 法务场景专用版.

核心能力：
1. 层级识别 + 语义角色 + 风险标签 + 置信度，一次调用全部输出
2. 修订 Word 文档识别（INSERTED/DELETED 状态影响层级判断）
3. 滑窗策略（长文档分段处理，重叠区域用于上下文连贯性）
4. 上下文感知重判（ContextAwareAgent，用于高精度场景）

输出 JSON Schema:
{
  "sections": [
    {
      "index": int,
      "level": int | null,
      "role": str,
      "heading": str,
      "heading_clean": str,
      "content": str,
      "confidence": float,
      "risk_tags": list[str],
      "notes": str
    }
  ]
}
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import SecretStr

from kimi_fabao.core.models import RiskTag, Section
from kimi_fabao.extractors.base_extractor import BaseExtractor
from kimi_fabao.prompts import (
    build_context_reclassify_prompt,
    build_section_prompt,
    serialize_blocks,
    serialize_context_window,
)

# 延迟导入，兼容配置未就绪的情况
anthropic = None
openai = None

if TYPE_CHECKING:
    from kimi_fabao.core.models import Block, Document


@dataclass
class LLMConfig:
    """LLM 调用配置（法务场景扩展）."""

    provider: Literal["anthropic", "openai", "kimi_coding"] = "anthropic"
    model: str = "claude-sonnet-4-20250514"
    api_key: SecretStr | None = None
    base_url: str | None = None   # 支持自定义端点（如 Kimi Code Anthropic 兼容端点）
    max_tokens: int = 8000
    temperature: float = 0.0

    # 滑窗参数
    window_size: int = 40
    window_overlap: int = 8

    # 风险标签检测（可选独立调用）
    enable_risk_detection: bool = True

    # 置信度阈值（低于此值触发 ContextAwareAgent 重判）
    confidence_threshold: float = 0.75

    @classmethod
    def from_env(cls) -> LLMConfig:
        provider = os.getenv("LLM_PROVIDER", "anthropic")
        model = os.getenv("DEFAULT_MODEL", "claude-sonnet-4-20250514")
        base_url = os.getenv("LLM_BASE_URL", None)
        api_key_raw = (
            os.getenv("ANTHROPIC_API_KEY")
            or os.getenv("KIMI_API_KEY")
            or os.getenv("KIMI_CODE_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        )
        return cls(
            provider=provider,
            model=model,
            api_key=SecretStr(api_key_raw) if api_key_raw else None,
            base_url=base_url,
            max_tokens=int(os.getenv("MAX_TOKENS_PER_CALL", "8000")),
            temperature=0.0,
            window_size=int(os.getenv("SLIDING_WINDOW_SIZE", "40")),
            window_overlap=int(os.getenv("SLIDING_WINDOW_OVERLAP", "8")),
            enable_risk_detection=os.getenv("ENABLE_RISK_DETECTION", "true").lower() == "true",
            confidence_threshold=float(os.getenv("CONFIDENCE_THRESHOLD", "0.75")),
        )


class LLMExtractor(BaseExtractor):
    """基于 LLM 的法务场景结构提取器.

    提取能力：层级 + 角色 + 置信度 + 风险标签（一次性输出）
    """

    name = "llm_extractor"
    description = (
        "LLM 零样本/小样本识别合同嵌套层级结构，"
        "包含语义角色、置信度评估、法律风险标签"
    )

    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig.from_env()

    # ─── 主入口 ─────────────────────────────────────────────

    def extract(self, document: "Document") -> list[Section]:
        blocks = document.blocks
        if not blocks:
            return []

        has_revisions = document.has_revisions

        # 滑窗分块
        windows = self._create_sliding_windows(blocks)
        window_results: list[list[dict]] = []

        for i, window_blocks in enumerate(windows):
            serialized = serialize_blocks(window_blocks, include_revision=has_revisions)

            # 构建 Prompt（根据文档类型选择对应 System）
            system, user = build_section_prompt(
                block_list=serialized,
                window_idx=i + 1,
                total_windows=len(windows),
                has_revisions=has_revisions,
                few_shot=True,
            )

            # 调用 LLM
            raw = self._call_llm(system, user)
            parsed = self._parse_llm_output(raw)

            # 过滤非法项（index 越界等）
            parsed = [p for p in parsed if isinstance(p.get("index"), int)]

            window_results.append(parsed)

        # 合并窗口结果
        merged_items = self._merge_windows(window_results, len(blocks))

        # 构建 Section 树
        sections = self._build_section_tree(merged_items, blocks)

        # 置信度低于阈值 → 触发上下文重判（可选，仅高精度模式）
        sections = self._refine_low_confidence(sections, blocks)

        return sections

    # ─── 滑窗 ────────────────────────────────────────────────

    def _create_sliding_windows(
        self, blocks: list["Block"]
    ) -> list[tuple[int, list["Block"]]]:
        """将块列表切分为重叠的滑窗."""
        size = self.config.window_size
        overlap = self.config.window_overlap
        step = size - overlap
        windows = []
        start = 0
        while start < len(blocks):
            windows.append(blocks[start : start + size])
            start += step
        return windows

    # ─── LLM 调用 ────────────────────────────────────────────

    def _call_llm(self, system: str, user: str) -> str:
        global anthropic, openai
        if anthropic is None:
            import anthropic as _a
            anthropic = _a
        if openai is None:
            import openai as _o
            openai = _o

        if self.config.provider == "anthropic":
            return self._call_anthropic(system, user)
        elif self.config.provider == "kimi_coding":
            return self._call_anthropic(system, user)  # 复用，但 base_url 不同
        else:
            return self._call_openai(system, user)

    def _call_anthropic(self, system: str, user: str) -> str:
        kwargs: dict = {
            "api_key": (
                self.config.api_key.get_secret_value()
                if self.config.api_key
                else None
            ),
        }
        if self.config.base_url:
            kwargs["base_url"] = self.config.base_url
        client = anthropic.Anthropic(**kwargs)
        response = client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return response.content[0].text

    def _call_openai(self, system: str, user: str) -> str:
        kwargs: dict = {
            "api_key": (
                self.config.api_key.get_secret_value()
                if self.config.api_key
                else None
            ),
        }
        if self.config.base_url:
            kwargs["base_url"] = self.config.base_url
        client = openai.OpenAI(**kwargs)
        response = client.chat.completions.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return response.choices[0].message.content or ""

    # ─── 解析 LLM 输出 ─────────────────────────────────────

    def _parse_llm_output(self, raw: str) -> list[dict]:
        """从 LLM 输出中提取 JSON 数组."""
        # 策略1：提取 markdown code block
        match = re.search(
            r"```(?:json)?\s*(\{[\s\S]*?\}|\[[\s\S]*?\])\s*```",
            raw,
            re.MULTILINE,
        )
        if match:
            json_str = match.group(1)
        else:
            # 策略2：从原始文本中提取 JSON（找第一个 { 或 [ 到最后一个 } 或 ])
            stripped = raw.strip()
            start = stripped.find("{")
            if start == -1:
                start = stripped.find("[")
            if start != -1:
                # 从找到的位置向后，找到对称的结束位置
                json_str = self._extract_balanced_json(stripped[start:])
            else:
                json_str = stripped

        parsed = json.loads(json_str)

        # 兼容 {"sections": [...]} 和直接 [...] 两种格式
        if isinstance(parsed, dict) and "sections" in parsed:
            return parsed["sections"]
        if isinstance(parsed, list):
            return parsed

        return []

    def _extract_balanced_json(self, s: str) -> str:
        """提取平衡的 JSON 字符串（处理嵌套）。"""
        depth = 0
        end = -1
        for i, c in enumerate(s):
            if c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        return s[:end] if end != -1 else s

    # ─── 合并 ───────────────────────────────────────────────

    def _merge_windows(
        self, window_results: list[list[dict]], total_blocks: int
    ) -> list[dict]:
        """将多个窗口的提取结果合并为全局有序列表."""
        all_items: list[dict] = []

        for window_idx, result in enumerate(window_results):
            for item in result:
                # 每个 item 的 index 是相对于窗口的，需要转换为全局索引
                local_index = item.get("index", 0)
                step = self.config.window_size - self.config.window_overlap
                global_index = window_idx * step + local_index

                if global_index < total_blocks:
                    all_items.append({**item, "_global_index": global_index})

        # 按全局索引排序
        all_items.sort(key=lambda x: x["_global_index"])

        # 去掉临时字段
        for item in all_items:
            item.pop("_global_index", None)

        # 去除重复（同一 global_index 有多条，取置信度最高的）
        seen: dict[int, dict] = {}
        for item in all_items:
            idx = item.get("index", 0)
            if idx not in seen:
                seen[idx] = item
            else:
                # 置信度比较，保留更高的
                prev_conf = seen[idx].get("confidence", 0)
                curr_conf = item.get("confidence", 0)
                if curr_conf > prev_conf:
                    seen[idx] = item

        return list(seen.values())

    # ─── Section 树构建 ────────────────────────────────────

    def _build_section_tree(
        self, items: list[dict], blocks: list["Block"]
    ) -> list[Section]:
        """将扁平 JSON 项列表构建为嵌套 Section 树.

        核心算法：栈模拟（单调栈），跟踪当前层级深度。
        - 遇到新节点：弹出栈中 level >= 当前 level 的节点
        - 新节点压栈
        - 最终栈中元素构成树的根节点
        """
        if not items:
            return []

        root: list[Section] = []
        stack: list[tuple[int, Section]] = []  # (level, section)

        for idx, item in enumerate(items):
            level = item.get("level")
            if level is None:
                # 普通段落，跳过（内容已归入父节点 content）
                continue

            # 解析风险标签
            risk_tags_raw = item.get("risk_tags", [])
            risk_tags: list[RiskTag] = []
            for tag_str in risk_tags_raw:
                try:
                    risk_tags.append(RiskTag(tag_str))
                except ValueError:
                    pass

            # 获取对应的 Block
            raw_blocks = []
            item_idx = item.get("index", 0)
            if item_idx < len(blocks):
                raw_blocks = [blocks[item_idx]]

            section = Section(
                id=f"s{idx:05d}",
                level=level,
                heading=item.get("heading", ""),
                heading_raw=item.get("heading", ""),
                role=item.get("role"),
                content=item.get("content", ""),
                raw_blocks=raw_blocks,
                confidence=item.get("confidence", 1.0),
                risk_tags=risk_tags,
                has_revision=any(
                    b.revision.status.value != "unchanged"
                    for b in raw_blocks
                ) if raw_blocks else False,
                notes=item.get("notes", ""),
            )

            # 弹出栈中层级 >= 当前 level 的节点（向上回溯）
            while stack and stack[-1][0] >= level:
                stack.pop()

            if stack:
                # 当前节点挂到栈顶节点的 children（需要重建父节点）
                parent_level, parent_section = stack[-1]
                # 重建父节点，追加子节点
                new_parent = parent_section.add_child(section)
                # 更新栈中父节点（替换）
                stack[-1] = (parent_level, new_parent)
            else:
                # 根节点
                root.append(section)

            stack.append((level, section))

        return self._collapse_paragraphs(root, blocks)

    def _collapse_paragraphs(
        self, sections: list[Section], blocks: list["Block"]
    ) -> list[Section]:
        """合并相邻的普通段落内容到最近的父 Section.

        策略：遍历 Block，将非标题块的内容追加到最近的 Section.content。
        """
        if not blocks or not sections:
            return sections

        # 建立 index → section 的映射
        section_by_start: dict[int, Section] = {}
        for sec in sections:
            if sec.raw_blocks:
                first_block = sec.raw_blocks[0]
                # 从 block id 提取序号
                m = re.search(r"-b(\d+)", first_block.id)
                if m:
                    section_by_start[int(m.group(1))] = sec

        # 收集所有标题 block 的索引
        heading_indices = set(section_by_start.keys())

        # 对非标题块分配内容
        content_map: dict[str, str] = {}  # section_id → content
        current_section_id: str | None = None

        for block in blocks:
            m = re.search(r"-b(\d+)", block.id)
            if not m:
                continue
            block_idx = int(m.group(1))

            if block_idx in heading_indices:
                # 找到对应 section
                for sec in sections:
                    if sec.raw_blocks and sec.raw_blocks[0].id == block.id:
                        current_section_id = sec.id
                        break
            else:
                # 非标题块 → 追加到当前 section
                if current_section_id:
                    content_map[current_section_id] = (
                        content_map.get(current_section_id, "")
                        + block.text
                        + " "
                    )

        # 返回更新后的 sections（只更新有内容的节点）
        result = []
        for sec in sections:
            new_content = content_map.get(sec.id, sec.content)
            if new_content != sec.content:
                sec = Section(
                    id=sec.id,
                    level=sec.level,
                    heading=sec.heading,
                    heading_raw=sec.heading_raw,
                    role=sec.role,
                    content=new_content.strip(),
                    raw_blocks=sec.raw_blocks,
                    children=sec.children,
                    confidence=sec.confidence,
                    risk_tags=sec.risk_tags,
                    has_revision=sec.has_revision,
                    notes=sec.notes,
                )
            result.append(sec)

        return result

    # ─── 低置信度区域重判 ─────────────────────────────────

    def _refine_low_confidence(
        self, sections: list[Section], blocks: list["Block"]
    ) -> list[Section]:
        """对置信度低于阈值的 Section 进行上下文重判.

        仅在 configured 且 config.confidence_threshold < 1.0 时触发。
        """
        threshold = self.config.confidence_threshold

        refined: list[Section] = []
        for section in sections:
            if section.confidence < threshold:
                # 找到 section 对应的 block index
                block_idx = 0
                if section.raw_blocks:
                    m = re.search(r"-b(\d+)", section.raw_blocks[0].id)
                    if m:
                        block_idx = int(m.group(1))

                # 调用上下文重判
                prev, current, next = serialize_context_window(
                    blocks, block_idx, context_lines=3
                )
                system, user = build_context_reclassify_prompt(prev, current, next)

                try:
                    raw = self._call_llm(system, user)
                    data = json.loads(self._extract_balanced_json(raw))

                    corrected_level = data.get("level", section.level)
                    corrected_role = data.get("role", section.role)
                    new_confidence = data.get("confidence", section.confidence)
                    notes = data.get("notes", section.notes) or section.notes

                    section = Section(
                        id=section.id,
                        level=corrected_level if corrected_level else section.level,
                        heading=section.heading,
                        heading_raw=section.heading_raw,
                        role=corrected_role or section.role,
                        content=section.content,
                        raw_blocks=section.raw_blocks,
                        children=section.children,
                        confidence=new_confidence or section.confidence,
                        risk_tags=section.risk_tags,
                        has_revision=section.has_revision,
                        notes=f"{section.notes} [重判]: {notes}".strip(),
                    )
                except Exception:
                    # 重判失败，保留原值
                    pass

            # 递归处理子节点
            if section.children:
                refined_children = self._refine_low_confidence(
                    section.children, blocks
                )
                section = Section(
                    id=section.id,
                    level=section.level,
                    heading=section.heading,
                    heading_raw=section.heading_raw,
                    role=section.role,
                    content=section.content,
                    raw_blocks=section.raw_blocks,
                    children=refined_children,
                    confidence=section.confidence,
                    risk_tags=section.risk_tags,
                    has_revision=section.has_revision,
                    notes=section.notes,
                )

            refined.append(section)

        return refined