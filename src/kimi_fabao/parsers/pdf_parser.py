"""PDF 解析器 — 使用 PyMuPDF 提取文本块 + 视觉特征."""

from __future__ import annotations

import re
from pathlib import Path

import fitz  # PyMuPDF

from kimi_fabao.core.models import Block, BlockType, Document, VisualFeatures
from kimi_fabao.core.parser_protocol import ParserProtocol


class PdfParser(ParserProtocol):
    """使用 PyMuPDF 解析 PDF，提取带视觉特征的文本块."""

    name = "pdf_parser"

    def supported_extensions(self) -> tuple[str, ...]:
        return (".pdf", ".PDF")

    def parse(self, file_path: str | Path) -> Document:
        file_path = Path(file_path)
        doc_id = _sanitize_id(file_path.stem)

        doc = fitz.open(str(file_path))
        blocks: list[Block] = []
        block_index = 0

        for page_num, page in enumerate(doc, start=1):
            # 提取带布局信息的文本
            blocks_on_page = page.get_text("dict")["blocks"]

            for raw_block in blocks_on_page:
                if raw_block.get("type") != 0:  # 0 = text block
                    continue

                for line in raw_block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span["text"].strip()
                        if not text:
                            continue

                        visual = VisualFeatures(
                            font_name=span.get("font", ""),
                            font_size=span.get("size", 0),
                            is_bold="Bold" in span.get("font", ""),
                            is_italic="Italic" in span.get("font", ""),
                            left=span.get("origin", [0, 0])[0],
                            top=span.get("origin", [0, 0])[1],
                            width=span.get("bbox", [0, 0, 0, 0])[2]
                            - span.get("bbox", [0, 0, 0, 0])[0],
                            height=span.get("bbox", [0, 0, 0, 0])[3]
                            - span.get("bbox", [0, 0, 0, 0])[1],
                            page_number=page_num,
                            source_index=block_index,
                        )

                        # 推断标题层级：字体 > 某个阈值 或含编号模式
                        inferred = self._infer_heading(visual, text)

                        block = Block(
                            id=f"{doc_id}-b{block_index:04d}",
                            block_type=BlockType.HEADING if inferred else BlockType.TEXT,
                            text=text,
                            raw_text=span.get("text", text),
                            visual=visual,
                            inferred_level=inferred,
                        )
                        blocks.append(block)
                        block_index += 1

        doc.close()

        return Document(
            id=doc_id,
            source_path=str(file_path),
            source_type="pdf",
            blocks=blocks,
            metadata={
                "page_count": str(len(doc)),
                "parser": self.name,
            },
        )

    def _infer_heading(self, visual: VisualFeatures, text: str) -> int | None:
        """基于视觉特征和文本模式推断是否为标题及层级.

        策略：
        - 字体 >= 14pt → Level 1 (大标题)
        - 字体 >= 12pt → Level 2 (小标题)
        - 含 "第X条"、"第X章" 等模式 → 强化为标题
        """
        HEADING_PATTERNS = [
            r"^第[一二三四五六七八九十百千\d]+[章节条款项节]",
            r"^[一二三四五六七八九十]+[\s　]+",
            r"^\d+[\.、]\s*\S",
            r"^(CHAPTER|Chapter|SECTION|Section|ARTICLE|Article)\s",
            r"^[A-Z][A-Z\s]{3,}",  # 全大写短词
        ]

        is_numbered_heading = any(re.search(p, text) for p in HEADING_PATTERNS)
        font_size = visual.font_size or 0

        if font_size >= 16 or (is_numbered_heading and font_size >= 12):
            return 1
        elif font_size >= 12 or is_numbered_heading:
            return 2
        elif visual.is_bold and font_size >= 10:
            return 3
        return None