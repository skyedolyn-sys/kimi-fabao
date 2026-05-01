"""Word 解析器 — 支持干净文档和追踪修订文档.

修订痕迹处理逻辑（基于 OOXML/w:ins/w:del）：
- w:ins（插入）：text = 新文本，revision.status = INSERTED
- w:del（删除）：deleted_text = 被删文本，revision.status = DELETED
  （当前显示文本不含已删除内容，与 Word 修订模式行为一致）
- 无修订标记：revision.status = UNCHANGED

XML 解析路径（python-docx 原生 API 无法读取修订，需直接操作 XML）：
  Document.xml → lxml 解析 → 遍历 w:p（段落）→ w:r（文字块）→ w:ins/w:del
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

from lxml import etree  # 需要 pip install lxml
from docx import Document as DocxDocument
from docx.shared import Pt

from kimi_fabao.core.models import (
    Block,
    BlockType,
    Document as DocStructDocument,
    RevisionInfo,
    RevisionStatus,
    SourceType,
    VisualFeatures,
)
from kimi_fabao.core.parser_protocol import ParserProtocol


# Word XML 命名空间
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


class DocxParser(ParserProtocol):
    """解析 .docx，支持干净文档和追踪修订文档."""

    name = "docx_parser"

    def supported_extensions(self) -> tuple[str, ...]:
        return (".docx", ".DOCX")

    def parse(self, file_path: str | Path) -> DocStructDocument:
        file_path = Path(file_path)
        doc_id = _sanitize_id(file_path.stem)

        doc = DocxDocument(str(file_path))

        # 检测是否含修订痕迹（扫描 w:ins / w:del）
        has_revisions = self._detect_revisions(doc)

        if has_revisions:
            # 走 XML 路径，提取修订信息
            blocks = self._parse_with_revisions(doc, doc_id)
        else:
            # 走快速路径，纯文字提取
            blocks = self._parse_clean(doc, doc_id)

        return DocStructDocument(
            id=doc_id,
            source_path=str(file_path),
            source_type=SourceType.DOCX_TRACKED if has_revisions else SourceType.DOCX_CLEAN,
            has_revisions=has_revisions,
            blocks=blocks,
            metadata={
                "paragraph_count": str(len(doc.paragraphs)),
                "table_count": str(len(doc.tables)),
                "parser": self.name,
                "has_revisions": str(has_revisions),
            },
        )

    # ─── 修订检测 ──────────────────────────────────────────

    def _detect_revisions(self, doc: DocxDocument) -> bool:
        """通过 XML 扫描检测文档是否含 w:ins / w:del."""
        xml_str = doc.element.xml
        return bool(
            b"w:ins " in xml_str.encode() or b"w:del " in xml_str.encode()
        )

    # ─── XML 路径（追踪修订）────────────────────────────────

    def _parse_with_revisions(self, doc: DocxDocument, doc_id: str) -> list[Block]:
        """深度解析 Word XML，提取修订痕迹."""
        blocks: list[Block] = []
        block_idx = 0

        root = etree.fromstring(doc.element.xml.encode("utf-8"))

        # 遍历所有段落（w:p）
        for para in root.iter(f"{{{W_NS}}}p"):
            # 获取段落视觉样式
            ppr = para.find(f"{{{W_NS}}}pPr")
            visual = self._extract_para_style(ppr, doc)
            heading_level = self._extract_heading_level(ppr)

            # 收集段落中的所有文字片段（逐 w:r）
            segments = self._extract_segments(para)

            if not segments:
                continue

            # 合并同一修订状态的连续片段
            merged = self._merge_segments(segments)

            for seg in merged:
                text = seg["text"].strip()
                if not text:
                    continue

                revision = seg["revision"]

                # 推断层级
                inferred = heading_level or self._infer_from_visual(visual, text)

                block = Block(
                    id=f"{doc_id}-b{block_idx:05d}",
                    block_type=BlockType.HEADING if inferred else BlockType.TEXT,
                    text=text,
                    raw_text=text,  # 修订模式下 raw = display（已处理删除）
                    deleted_text=seg.get("deleted", ""),
                    visual=visual,
                    revision=revision,
                    inferred_level=inferred,
                )
                blocks.append(block)
                block_idx += 1

        # 解析表格
        tables = doc.element.body.iter(f"{{{W_NS}}}tbl")
        for table_idx, table in enumerate(tables):
            for row_idx, row in enumerate(table.iter(f"{{{W_NS}}}tr")):
                cells = row.iter(f"{{{W_NS}}}tc")
                for cell in cells:
                    cell_text = "".join(
                        t.text or "" for t in cell.iter(f"{{{W_NS}}}t")
                    )
                    if cell_text.strip():
                        blocks.append(
                            Block(
                                id=f"{doc_id}-t{table_idx}r{row_idx}-b{block_idx:05d}",
                                block_type=BlockType.TABLE_ROW,
                                text=cell_text.strip(),
                                raw_text=cell_text,
                                visual=VisualFeatures(source_index=block_idx),
                            )
                        )
                        block_idx += 1

        return blocks

    def _extract_segments(
        self, para: etree._Element
    ) -> list[dict]:
        """从段落 XML 中提取所有文字片段及其修订状态."""
        segments = []

        for child in para:
            tag = etree.QName(child.tag).localname

            if tag == "r":  # 普通文字
                for t in child.iter(f"{{{W_NS}}}t"):
                    if t.text:
                        segments.append({
                            "text": t.text,
                            "status": RevisionStatus.UNCHANGED,
                            "author": None,
                            "date": None,
                        })

            elif tag == "ins":  # 插入
                author = child.get(f"{{{W_NS}}}author")
                date = child.get(f"{{{W_NS}}}date")
                for t in child.iter(f"{{{W_NS}}}t"):
                    if t.text:
                        segments.append({
                            "text": t.text,
                            "status": RevisionStatus.INSERTED,
                            "author": author,
                            "date": date,
                        })

            elif tag == "del":  # 删除
                author = child.get(f"{{{W_NS}}}author")
                date = child.get(f"{{{W_NS}}}date")
                # deleted_text：不显示在当前文本，但保留供审查
                for t in child.iter(f"{{{W_NS}}}delText"):
                    if t.text:
                        segments.append({
                            "text": "",  # 不显示删除内容
                            "deleted": t.text,  # 保留删除文本
                            "status": RevisionStatus.DELETED,
                            "author": author,
                            "date": date,
                        })

        return segments

    def _merge_segments(self, segments: list[dict]) -> list[dict]:
        """合并相邻的同状态片段."""
        if not segments:
            return []

        merged = []
        current = {**segments[0]}

        for seg in segments[1:]:
            if seg["status"] == current["status"] and seg["author"] == current.get("author"):
                current["text"] += seg["text"]
                if seg.get("deleted"):
                    current["deleted"] = (current.get("deleted") or "") + seg["deleted"]
            else:
                merged.append(current)
                current = {**seg}

        merged.append(current)
        return merged

    # ─── 快速路径（干净文档）────────────────────────────────

    def _parse_clean(self, doc: DocxDocument, doc_id: str) -> list[Block]:
        """干净 Word 文档的快速解析."""
        blocks: list[Block] = []
        block_idx = 0

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style_name = para.style.name if para.style else ""
            heading_level = self._style_to_level(style_name)

            first_run = para.runs[0] if para.runs else None
            is_bold = any(r.bold for r in para.runs) if para.runs else False
            font_size = (
                first_run.font.size.pt
                if first_run and first_run.font.size
                else None
            )

            visual = VisualFeatures(
                font_name=first_run.font.name if first_run else None,
                font_size=font_size,
                is_bold=is_bold,
                is_italic=any(r.italic for r in para.runs) if para.runs else False,
                indentation=(
                    para.paragraph_format.left_indent.pt
                    if para.paragraph_format.left_indent
                    else 0
                ),
                page_number=None,
                source_index=block_idx,
            )

            inferred = heading_level or self._infer_from_visual(visual, text)

            block = Block(
                id=f"{doc_id}-b{block_idx:05d}",
                block_type=BlockType.HEADING if inferred else BlockType.TEXT,
                text=text,
                raw_text=text,
                deleted_text="",
                visual=visual,
                revision=RevisionInfo(),
                inferred_level=inferred,
            )
            blocks.append(block)
            block_idx += 1

        # 表格
        for table_idx, table in enumerate(doc.tables):
            for row_idx, row in enumerate(table.rows):
                for cell in row.cells:
                    for para in cell.paragraphs:
                        text = para.text.strip()
                        if text:
                            blocks.append(
                                Block(
                                    id=f"{doc_id}-t{table_idx}r{row_idx}-b{block_idx:05d}",
                                    block_type=BlockType.TABLE_ROW,
                                    text=text,
                                    raw_text=text,
                                    deleted_text="",
                                    visual=VisualFeatures(source_index=block_idx),
                                    revision=RevisionInfo(),
                                )
                            )
                            block_idx += 1

        return blocks

    # ─── 样式提取 ─────────────────────────────────────────

    def _extract_para_style(
        self, ppr: etree._Element | None, doc: DocxDocument
    ) -> VisualFeatures:
        """从段落属性（w:pPr）中提取视觉样式."""
        if ppr is None:
            return VisualFeatures()

        # 缩进
        ind = ppr.find(f"{{{W_NS}}}ind")
        left_indent = 0.0
        first_line_indent = 0.0
        if ind is not None:
            left_indent = float(ind.get(f"{{{W_NS}}}left", 0) or 0) / 20  # twips → pts
            first_line_indent = float(ind.get(f"{{{W_NS}}}firstLine", 0) or 0) / 20

        # 字体大小（w:sz，半分单位）
        rpr = ppr.find(f"{{{W_NS}}}rPr")
        font_size = None
        is_bold = False
        font_name = None

        if rpr is not None:
            sz = rpr.find(f"{{{W_NS}}}sz")
            if sz is not None:
                font_size = float(sz.get(f"{{{W_NS}}}val", 0)) / 2  # half-points → pts
            is_bold = rpr.find(f"{{{W_NS}}}b") is not None
            rFonts = rpr.find(f"{{{W_NS}}}rFonts")
            if rFonts is not None:
                font_name = rFonts.get(f"{{{W_NS}}}ascii") or rFonts.get(f"{{{W_NS}}}hAnsi")

        return VisualFeatures(
            font_name=font_name,
            font_size=font_size,
            is_bold=is_bold,
            indentation=left_indent,
            first_line_indent=first_line_indent,
        )

    def _extract_heading_level(self, ppr: etree._Element | None) -> int | None:
        """从段落属性提取 Word 内置 Heading 样式级别."""
        if ppr is None:
            return None

        pStyle = ppr.find(f"{{{W_NS}}}pStyle")
        if pStyle is None:
            return None

        style_val = pStyle.get(f"{{{W_NS}}}val", "")
        return self._style_to_level(style_val)

    def _style_to_level(self, style_name: str) -> int | None:
        """将 Word 内置样式名映射为层级数."""
        m = re.search(r"Heading\s*(\d)", style_name, re.IGNORECASE)
        if m:
            return int(m.group(1))
        m2 = re.search(r"标题\s*(\d)", style_name)
        if m2:
            return int(m2.group(1))
        return None

    def _infer_from_visual(self, visual: VisualFeatures, text: str) -> int | None:
        """无 Style 时，基于视觉特征推断层级."""
        HEADING_PATTERNS = [
            r"^第[一二三四五六七八九十百千\d]+[章节条款项节部]",
            r"^[一二三四五六七八九十]+[\s　]+",
            r"^\d+[\.、]\s*\S",
        ]
        is_numbered = any(re.search(p, text) for p in HEADING_PATTERNS)
        fs = visual.font_size or 0

        if fs >= 14 or (is_numbered and fs >= 11):
            return 1
        elif fs >= 12 or is_numbered:
            return 2
        elif visual.is_bold and fs >= 10:
            return 3
        return None


def _sanitize_id(name: str) -> str:
    """将文件名规范化为安全的 ID 字符串."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)