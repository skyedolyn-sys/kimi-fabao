"""解析器模块 — 将不同格式文件解析为统一的 Block 列表."""

from kimi_fabao.core.parser_protocol import ParserProtocol
from kimi_fabao.parsers.pdf_parser import PdfParser
from kimi_fabao.parsers.docx_parser import DocxParser
from kimi_fabao.parsers.unified_parser import UnifiedParser

__all__ = [
    "ParserProtocol",
    "PdfParser",
    "DocxParser",
    "UnifiedParser",
]