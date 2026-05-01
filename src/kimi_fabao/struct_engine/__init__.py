"""文档结构识别核心引擎.

对应用户架构中的 struct_engine/ 模块：

segmenter.py   — 将文档切分为逻辑块（Chunking），决定哪些文本在一起
level_logic.py — 调用 LLM 判定层级（Level 1/2/3...）
schema_map.py  — 映射到合同标准 JSON 结构

核心设计：
- Segmenter: 纯规则，基于视觉特征分块（不调用 LLM）
- LevelLogic: LLM 驱动，输入视觉特征 + 上下文字，输出层级判定
- SchemaMap: 将通用 Section 树映射为具体合同 Schema（如劳动合同、租赁合同）
"""

from kimi_fabao.extractors import LLMExtractor, HybridExtractor

__all__ = [
    "LLMExtractor",    # 语义层级判定器（LLM 驱动）
    "HybridExtractor",  # 混合策略（规则 + LLM）
]