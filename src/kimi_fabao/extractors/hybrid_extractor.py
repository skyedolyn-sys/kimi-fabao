"""混合提取器 — 规则 + LLM 联合策略.

策略：
1. 用规则快速识别高置信度的层级（字体/缩进/编号明确）
2. 不确定的块委托给 LLM 二次判断
3. 最终合并规则结果和 LLM 结果

优势：
- 降低 LLM 调用频率 → 节省 token 和延迟
- 对典型格式（标准合同）做到近乎实时
- 对复杂格式保留 LLM 的语义理解能力
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from kimi_fabao.core.models import Block, Document, Section
from kimi_fabao.extractors.base_extractor import BaseExtractor
from kimi_fabao.extractors.llm_extractor import LLMConfig, LLMExtractor

if TYPE_CHECKING:
    pass  # Section already imported above for runtime use


@dataclass
class HybridConfig:
    """混合提取器配置."""

    # 规则置信度阈值：>= 此值的块直接采纳，不再送 LLM
    rule_confidence_threshold: float = 0.85

    # LLM 处理批次大小（每批送多少块给 LLM）
    llm_batch_size: int = 30

    # 回退策略：当规则结果不足时触发 LLM
    fallback_to_llm: bool = True

    # 层级推断规则表（优先级从高到低）
    rules: list[dict] | None = None


class HybridExtractor(BaseExtractor):
    """规则 + LLM 混合结构提取器."""

    name = "hybrid_extractor"
    description = (
        "先用规则快速识别高置信度层级，"
        "剩余块委托 LLM 判断，最终合并结果"
    )

    # 内置默认规则（可被配置覆盖）
    DEFAULT_RULES: list[dict] = [
        {
            "name": "word_style_heading",
            "condition": lambda b: b.inferred_level is not None and b.inferred_level <= 2,
            "confidence": 0.95,
            "action": "accept",
        },
        {
            "name": "pdf_large_font",
            "condition": lambda b: b.visual.font_size and b.visual.font_size >= 14,
            "confidence": 0.80,
            "action": "accept",
        },
        {
            "name": "numbered_pattern",
            "condition": lambda b: _has_number_pattern(b.text),
            "confidence": 0.90,
            "action": "accept",
        },
        {
            "name": "bold_isolated",
            "condition": lambda b: b.visual.is_bold
            and len(b.text.split()) <= 15
            and b.inferred_level is None,
            "confidence": 0.60,  # 中等置信，需 LLM 进一步判断
            "action": "defer",
        },
    ]

    def __init__(
        self,
        config: HybridConfig | None = None,
        llm_config: LLMConfig | None = None,
    ):
        self.config = config or HybridConfig()
        self.rules = (self.config.rules or self.DEFAULT_RULES)
        self._llm_extractor = None
        if llm_config:
            self._llm_extractor = LLMExtractor(llm_config)

    def extract(self, document: Document) -> list[Section]:
        blocks = document.blocks
        if not blocks:
            return []

        # 阶段1：规则初筛
        accepted: list[tuple[Block, float]] = []  # (block, confidence)
        deferred: list[Block] = []

        for block in blocks:
            rule_result = self._apply_rules(block)
            if rule_result and rule_result["action"] == "accept":
                accepted.append((block, rule_result["confidence"]))
            else:
                deferred.append(block)

        # 阶段2：LLM 处理不确定块
        llm_sections: list[Section] = []
        if deferred and (self.config.fallback_to_llm or not accepted):
            llm_sections = self._extract_with_llm(deferred)

        # 阶段3：合并结果
        return self._merge_results(accepted, llm_sections, blocks)

    def _apply_rules(self, block: Block) -> dict | None:
        """依次应用规则，返回第一个匹配的规则结果."""
        for rule in self.rules:
            if rule["condition"](block):
                return {"action": rule["action"], "confidence": rule["confidence"]}
        return None

    def _extract_with_llm(self, blocks: list[Block]) -> list[Section]:
        """将不确定块分批送 LLM."""
        if not self._llm_extractor:
            # 降级：构造一个临时 Document 供 LLM 提取
            from kimi_fabao.core.models import Document
            temp_doc = Document(
                id="hybrid-temp",
                blocks=blocks,
                source_type="hybrid",
            )
            self._llm_extractor = LLMExtractor()
            return self._llm_extractor.extract(temp_doc)

        batch_size = self.config.llm_batch_size
        all_sections = []
        for i in range(0, len(blocks), batch_size):
            batch = blocks[i : i + batch_size]
            from kimi_fabao.core.models import Document
            temp_doc = Document(id=f"hybrid-batch-{i}", blocks=batch, source_type="hybrid")
            sections = self._llm_extractor.extract(temp_doc)
            all_sections.extend(sections)
        return all_sections

    def _merge_results(
        self,
        accepted: list[tuple[Block, float]],
        llm_sections: list[Section],
        all_blocks: list[Block],
    ) -> list[Section]:
        """合并规则采纳块和 LLM 输出，构建最终 Section 树."""
        # 简化实现：直接用 LLM 输出作为结果
        # 完整实现需要将 accepted 中的块映射到对应的 Section
        if llm_sections:
            return llm_sections

        # LLM 为空时，从 accepted 快速构建
        sections: list[Section] = []
        for block, confidence in accepted:
            sections.append(
                Section(
                    id=f"r-{block.id}",
                    level=block.inferred_level or 3,
                    heading=block.text,
                    role=block.heading_role or "section",
                    content="",
                    raw_blocks=[block],
                )
            )
        return sections


def _has_number_pattern(text: str) -> bool:
    """判断文本是否含编号模式（章/条/款/项等）."""
    import re

    patterns = [
        r"^第[一二三四五六七八九十百千\d]+[章节条款项节部]",
        r"^[一二三四五六七八九十]+[、\s]",
        r"^\d+[\.、\s]+",
        r"^[A-Z][\.、]",
        r"^（[一二三四五六七八九十]+）",
        r"^\([a-zA-Z\d]+\)",
    ]
    return any(re.search(p, text.strip()) for p in patterns)