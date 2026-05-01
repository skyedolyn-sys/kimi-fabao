"""文档读取层 — 提取文字 + 坐标 + 视觉特征.

对应用户架构中的 reader/ 模块：
- pdf_loader.py   → 使用 Docling 或 Marker 保持布局
- word_loader.py  → 提取 XML 中的样式元数据
- reader.py       → 统一入口，自动路由格式

当前实现基于 PyMuPDF + python-docx（轻量、无外部依赖）。
后续可接入 Docling/Marker 以获得更精确的布局保持能力。
"""

from kimi_fabao.parsers import UnifiedParser, PdfParser, DocxParser

__all__ = [
    "UnifiedParser",  # 统一入口，自动识别格式
    "PdfParser",      # PDF 解析器（基于 PyMuPDF）
    "DocxParser",     # Word 解析器（基于 python-docx）
]