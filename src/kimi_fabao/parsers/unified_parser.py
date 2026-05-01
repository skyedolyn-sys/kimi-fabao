"""统一解析器 — 根据文件扩展名自动路由到对应解析器."""

from __future__ import annotations

from pathlib import Path

from kimi_fabao.core.models import Document
from kimi_fabao.parsers.pdf_parser import PdfParser
from kimi_fabao.parsers.docx_parser import DocxParser


class UnifiedParser:
    """自动识别文件格式并调用对应解析器."""

    _parsers: list = None

    def __init__(self):
        self._parsers = [PdfParser(), DocxParser()]

    def parse(self, file_path: str | Path) -> Document:
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        for parser in self._parsers:
            if suffix in parser.supported_extensions():
                return parser.parse(file_path)

        raise ValueError(
            f"Unsupported file type: {suffix!r}. "
            f"Supported: {[ext for p in self._parsers for ext in p.supported_extensions()]}"
        )

    def supported_extensions(self) -> tuple[str, ...]:
        """聚合所有支持的扩展名."""
        return tuple(ext for p in self._parsers for ext in p.supported_extensions())