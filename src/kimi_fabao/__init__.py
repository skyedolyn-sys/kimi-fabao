"""合同/协议文档结构化提取器.

设计原则：
- 解析层 (reader): 提取文字 + 坐标 + 视觉特征
- 识别核心 (struct_engine): 切块 → LLM 层级判定 → 树构建
- Agent 修正层 (agent): 处理嵌套断裂、自检修正
- 导出层 (output): Markdown / 嵌套 JSON / Pydantic Model
"""

from kimi_fabao.core.models import Document, Section, Block, BlockType
from kimi_fabao.parsers import UnifiedParser, PdfParser, DocxParser
from kimi_fabao.extractors import LLMExtractor, HybridExtractor

__all__ = [
    "Document",
    "Section",
    "Block",
    "BlockType",
    "UnifiedParser",
    "PdfParser",
    "DocxParser",
    "LLMExtractor",
    "HybridExtractor",
]