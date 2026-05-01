"""核心数据模型 — 用 Pydantic v2 定义文档结构的类型系统.

法务场景设计要点：
- 修订痕迹追踪：Block 携带修订状态（插入/删除/修改）
- RAG-ready：每块含精确位置 + 父子路径，便于代入 LLM 问答
- 置信度标注：每条结构判断带 confidence，便于法务复核
- 风险关键词：Section 含法律风险标签（违约金/竞业限制/连带责任等）
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


# ─── 文档来源类型 ──────────────────────────────────────────

class SourceType(str, Enum):
    PDF = "pdf"
    DOCX_CLEAN = "docx_clean"         # 干净 Word
    DOCX_TRACKED = "docx_tracked"      # 带修订痕迹的 Word


# ─── 修订状态（用于 Word 追踪修订文档）──────────────────────

class RevisionStatus(str, Enum):
    """文本块的修订状态（仅 Word 追踪修订模式有效）."""
    UNCHANGED = "unchanged"            # 未修改
    INSERTED = "inserted"              # 新增（未删除线）
    DELETED = "deleted"                # 已删除（显示删除线）
    MOVED_FROM = "moved_from"          # 被移动（原位置）
    MOVED_TO = "moved_to"              # 移动到（新位置）
    FORMAT_CHANGE = "format_change"    # 格式变更（仅样式变化）


# ─── 文本块类型 ────────────────────────────────────────────

class BlockType(str, Enum):
    TEXT = "text"            # 普通段落
    HEADING = "heading"      # 标题（含层级推断）
    TABLE = "table"          # 表格
    TABLE_ROW = "table_row"  # 表格行
    IMAGE = "image"          # 图片/图表
    LIST_ITEM = "list_item"  # 列表项
    FOOTNOTE = "footnote"    # 脚注/尾注
    UNKNOWN = "unknown"      # 未能识别


# ─── 视觉特征（从 PDF/DOCX 中提取）────────────────────────────

class VisualFeatures(BaseModel):
    """单个文本块携带的视觉布局信息."""

    model_config = ConfigDict(frozen=True)

    font_name: str | None = None           # e.g. "Helvetica-Bold"
    font_size: float | None = None         # 磅值
    is_bold: bool = False
    is_italic: bool = False
    is_underlined: bool = False

    # 空间位置
    left: float | None = None             # pts
    top: float | None = None              # pts
    width: float | None = None            # pts
    height: float | None = None           # pts

    # 缩进（pts，区分层级）
    indentation: float = 0.0              # 左缩进
    first_line_indent: float = 0.0         # 首行缩进
    right_indent: float = 0.0             # 右缩进（少见，但存在）

    line_spacing: float | None = None

    # 来源追踪
    page_number: int | None = None        # 页码（PDF/打印版 Word）
    source_index: int = 0                 # 在原始块列表中的顺序


# ─── 修订信息（Word 追踪修订文档专用）───────────────────────

class RevisionInfo(BaseModel):
    """Word 文档修订痕迹信息（仅 tracked 模式有效）."""

    model_config = ConfigDict(frozen=True)

    status: RevisionStatus = RevisionStatus.UNCHANGED
    author: str | None = None              # 修订人
    revision_date: str | None = None        # 修订日期（ISO 格式）
    revision_id: str | None = None          # 修订唯一 ID（w:id）
    move_from_id: str | None = None         # 移动来源的修订 ID


# ─── 文本块 ────────────────────────────────────────────────

class Block(BaseModel):
    """文档解析后的最小单元 — 一个文本块（含视觉特征）.

    RAG 设计要点：
    - id 格式为 "doc_id-p{page}b{index}"，可精确定位来源
    - heading_path 记录从根到当前块的父标题链，RAG 代入时上下文丰富
    - block_type 区分段落/标题/表格，RAG 检索时可按类型过滤
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(description="全局唯一块 ID，格式: doc_id-p页b序")
    block_type: BlockType = BlockType.TEXT

    # 内容
    text: str = Field(description="当前文本（修订模式下：显示的文本，即去除已删除内容）")
    raw_text: str = Field(description="未处理的原始文本（含修订痕迹的完整文本）")
    deleted_text: str = Field(
        default="",
        description="已删除的文本内容（修订模式下），空表示无删除",
    )

    # 视觉
    visual: VisualFeatures = Field(default_factory=VisualFeatures)

    # 修订（Word tracked 模式专用）
    revision: RevisionInfo = Field(default_factory=RevisionInfo)

    # 结构推断（提取器填写，解析器不填）
    inferred_level: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="推断的标题层级 1-10，None 表示普通段落",
    )
    heading_role: str | None = Field(
        default=None,
        description="语义角色，如 'chapter', 'article', 'clause'",
    )

    # RAG 友好字段
    heading_path: list[str] = Field(
        default_factory=list,
        description="从根标题到当前块的父标题链（不含自身），RAG 代入时用",
    )

    def with_inferred_level(self, level: int) -> Block:
        return Block(
            id=self.id,
            block_type=BlockType.HEADING if level else self.block_type,
            text=self.text,
            raw_text=self.raw_text,
            deleted_text=self.deleted_text,
            visual=self.visual,
            revision=self.revision,
            inferred_level=level,
            heading_role=self.heading_role,
            heading_path=self.heading_path,
        )

    def with_heading_role(self, role: str) -> Block:
        return Block(
            id=self.id,
            block_type=self.block_type,
            text=self.text,
            raw_text=self.raw_text,
            deleted_text=self.deleted_text,
            visual=self.visual,
            revision=self.revision,
            inferred_level=self.inferred_level,
            heading_role=role,
            heading_path=self.heading_path,
        )

    def with_heading_path(self, path: list[str]) -> Block:
        return Block(
            id=self.id,
            block_type=self.block_type,
            text=self.text,
            raw_text=self.raw_text,
            deleted_text=self.deleted_text,
            visual=self.visual,
            revision=self.revision,
            inferred_level=self.inferred_level,
            heading_role=self.heading_role,
            heading_path=path,
        )


# ─── 风险标签（法务场景专用）────────────────────────────────

class RiskTag(str, Enum):
    """法律风险标签 — 法务场景核心标注."""
    # 违约金/赔偿类
    LIQUIDATED_DAMAGES = "liquidated_damages"      # 违约金
    PENALTY = "penalty"                             # 罚款
    INDEMNITY = "indemnity"                         # 损害赔偿

    # 责任类
    UNLIMITED_LIABILITY = "unlimited_liability"      # 无限连带责任
    JOINT_LIABILITY = "joint_liability"              # 连带责任
    EXEMPTION_CLAUSE = "exemption_clause"            # 免责条款

    # 限制类
    NON_COMPETE = "non_compete"                      # 竞业限制
    NON_SOLICITATION = "non_solicitation"            # 禁止挖人
    CONFIDENTIALITY = "confidentiality"              # 保密义务
    IP_ASSIGNMENT = "ip_assignment"                  # 知识产权归属

    # 期限/终止类
    AUTO_RENEWAL = "auto_renewal"                    # 自动续期
    UNILATERAL_TERMINATION = "unilateral_termination" # 单方解除权
    LONG_TERM_LOCK_IN = "long_term_lock_in"           # 长期锁定

    # 格式类（结构风险）
    CROSS_REFERENCE = "cross_reference"               # 交叉引用（合同内部）
    UNDEFINED_TERM = "undefined_term"                 # 未定义术语
    VAGUE_LANGUAGE = "vague_language"                # 模糊表述


# ─── 章节节点 ─────────────────────────────────────────────

class Section(BaseModel):
    """嵌套的章节树节点.

    法务场景扩展：
    - confidence: 层级判断的置信度（法务复核时重点关注低置信区域）
    - risk_tags: 当前章节包含的法律风险标签
    - revised: 是否含有修订痕迹
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(description="全局唯一章节 ID")
    level: int = Field(ge=1, le=10, description="层级深度，1=最高")

    # 标题
    heading: str = Field(description="章节标题文本（不含编号前缀）")
    heading_raw: str = Field(
        default="",
        description="含编号前缀的原始标题，如'第一条' vs '定义与解释'",
    )

    # 角色
    role: str | None = Field(
        default=None,
        description="语义角色：chapter/article/clause/sub_clause/paragraph",
    )

    # 内容
    content: str = Field(
        default="",
        description="章节主体文本（不含子章节标题的纯文本，方便全文检索）",
    )
    raw_blocks: list[Block] = Field(default_factory=list)

    # 子章节
    children: list[Section] = Field(default_factory=list)

    # 法务场景字段
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="本节层级判断置信度（法务复核重点关注 <0.8 的区域）",
    )
    risk_tags: list[RiskTag] = Field(
        default_factory=list,
        description="当前章节包含的法律风险标签",
    )
    has_revision: bool = Field(
        default=False,
        description="当前章节是否含修订痕迹",
    )
    notes: str = Field(
        default="",
        description="法务复核备注（如'疑似误识别'、'需人工确认'）",
    )

    def add_child(self, child: Section) -> Section:
        return Section(
            id=self.id,
            level=self.level,
            heading=self.heading,
            heading_raw=self.heading_raw,
            role=self.role,
            content=self.content,
            raw_blocks=self.raw_blocks,
            children=[*self.children, child],
            confidence=self.confidence,
            risk_tags=self.risk_tags,
            has_revision=self.has_revision,
            notes=self.notes,
        )

    def build_tree(self) -> dict:
        return {
            "id": self.id,
            "level": self.level,
            "heading": self.heading,
            "heading_raw": self.heading_raw,
            "role": self.role,
            "content": self.content,
            "children": [child.build_tree() for child in self.children],
            "confidence": self.confidence,
            "risk_tags": [t.value for t in self.risk_tags],
            "has_revision": self.has_revision,
            "notes": self.notes,
        }


# ─── 文档模型 ─────────────────────────────────────────────

class Document(BaseModel):
    """顶层文档模型 — 包含元信息 + 块列表 + 结构树."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(description="文档全局唯一 ID")
    source_path: str | None = Field(default=None, description="原始文件路径")
    source_type: SourceType = Field(default=SourceType.PDF, description="文档类型")

    # 修订模式标记
    has_revisions: bool = Field(
        default=False,
        description="是否包含修订痕迹（Word tracked changes）",
    )

    # 解析层
    blocks: list[Block] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)

    # 结构层（提取器生成）
    sections: list[Section] = Field(default_factory=list)

    # 统计
    @property
    def block_count(self) -> int:
        return len(self.blocks)

    @property
    def section_count(self) -> int:
        return self._count_sections(self.sections)

    @property
    def revision_block_count(self) -> int:
        """含修订痕迹的块数量."""
        return sum(
            1 for b in self.blocks
            if b.revision.status != RevisionStatus.UNCHANGED
        )

    def _count_sections(self, secs: list[Section]) -> int:
        total = len(secs)
        for s in secs:
            total += self._count_sections(s.children)
        return total

    def build_tree(self) -> dict:
        return {
            "id": self.id,
            "source_path": self.source_path,
            "source_type": self.source_type.value,
            "has_revisions": self.has_revisions,
            "metadata": self.metadata,
            "sections": [s.build_tree() for s in self.sections],
            "stats": {
                "block_count": self.block_count,
                "section_count": self.section_count,
                "revision_block_count": self.revision_block_count,
            },
        }