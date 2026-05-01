# 架构设计

> kimi-fabao 的完整架构设计与核心设计决策。

## 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                        输入层                                 │
│   PDF (.pdf)  │  Word 干净文档 (.docx)  │  Word 修订文档     │
└───────────────┴───────────────────────────┴──────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      解析层 (Parsers)                        │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐  │
│  │  PyMuPDF Parser │  │  Clean DOCX     │  │ Tracked     │  │
│  │  （字体/坐标/    │  │  Parser          │  │ DOCX Parser │  │
│  │   页面信息）     │  │  （python-docx） │  │ （lxml XML  │  │
│  └─────────────────┘  └─────────────────┘  │  w:ins/w:del）│  │
│                                          └─────────────┘  │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      核心模型 (Core)                          │
│         Block ──► Section ──► Section（树结构）               │
│    (text+visual+revision+inferred_level)                     │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    提取层 (Extractors)                       │
│  ┌────────────────┐              ┌────────────────────────┐ │
│  │ HybridExtractor │─────────────│  LLMExtractor          │ │
│  │  (规则预识别)    │              │  (滑窗分块 + 结构解析)  │ │
│  │  置信度 >0.9     │  置信度低    │  合并 + 结构树构建      │ │
│  └────────────────┘ ◄──────────── │  + 置信度标注           │ │
│                                   └────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                   Agent 修正层 (Agent)                       │
│  ┌────────────────┐  ┌────────────────┐  ┌──────────────┐   │
│  │ 层级回溯修正    │  │ 嵌套自检验证   │  │ 上下文重判   │   │
│  │ parent_id 补全  │  │confidence 阈值 │  │ ContextAware │   │
│  └────────────────┘  └────────────────┘  └──────────────┘   │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      输出层 (Output)                         │
│   JSON (程序化)  │  Markdown (律师阅读)  │  HTML 审阅报告  │
└─────────────────────────────────────────────────────────────┘
```

## 解析层 (Parsers)

### PDF Parser — PyMuPDF

提取信息：
- 文本内容（按行/段落分割）
- 字体名称、大小、颜色
- 位置坐标（x, y, width, height）
- 所在页码

### DOCX Parser — python-docx + lxml

两条解析路径：

**快速路径（干净文档）**：
- python-docx API 提取文字 + 样式
- 基于 Word 内置样式（Heading 1-9）识别标题

**XML 路径（含修订）**：
- 直接解析 OOXML：`document.xml`
- lxml 遍历 `w:ins` / `w:del` 标记
- 提取修订作者、时间、状态
- `deleted_text` 字段保留被删内容（当前文本不显示）

## 核心模型 (Core)

### Block — 最小结构单元

```python
class Block(BaseModel):
    id: str                           # 唯一标识: "{doc_id}-b{index:05d}"
    block_type: BlockType             # TEXT | HEADING | TABLE_ROW
    text: str                         # 显示文本（修订模式下不包含删除内容）
    raw_text: str                     # 原始 OCR / 解析文本
    deleted_text: str = ""            # 被删除的修订内容（供审阅对比）
    visual: VisualFeatures            # 视觉特征（字体/缩进/坐标）
    revision: RevisionInfo           # 修订信息（author/date/status）
    inferred_level: int | None        # 规则推断的标题层级（1-3）
```

### Section — 嵌套树节点

```python
class Section(BaseModel):
    id: str
    level: int                        # 标题层级（1 = 章，2 = 条，3 = 款）
    title: str                        # 章节标题
    heading_path: list[str]           # 父标题链: ["第一章 总则", "第二条"]
    parent_id: str | None             # 直接父节点 ID
    child_ids: list[str]              # 子节点 ID 列表
    confidence: float                 # 置信度 0.0-1.0
    risk_tags: list[str]              # 法律风险标签
    revision: RevisionInfo           # 修订信息
    block_ids: list[str]              # 对应的 Block IDs
```

### Document — 顶层容器

```python
class Document(BaseModel):
    id: str
    source_path: str
    source_type: SourceType           # PDF | DOCX_CLEAN | DOCX_TRACKED
    has_revisions: bool               # 是否有修订痕迹
    blocks: list[Block]               # 原始文本块列表
    sections: list[Section]           # 提取的结构树
    metadata: dict[str, str]          # 解析元信息
```

## 提取层 (Extractors)

### HybridExtractor — 规则 + LLM 混合

```
输入 blocks[]
     │
     ├─► 规则预识别（正则 + 视觉特征）
     │        │
     │        ├─ 置信度 ≥ 0.9 → 直接采纳
     │        ├─ 置信度 0.75-0.9 → LLM 校验
     │        └─ 置信度 < 0.75 → LLM 重判
     │
     └─► LLM 滑窗提取（规则无法处理时）
              └─ 置信度 < 0.75 → ContextAwareAgent 重判
```

### LLMExtractor — 滑窗 + 结构树构建

1. **滑窗分块**：按 `SLIDING_WINDOW_SIZE` 分批处理
2. **序列化**：每批格式化为结构化文本块序列
3. **Prompt 调用**：LLM 输出 JSON 格式的结构列表
4. **合并去重**：相邻窗口重叠部分去重
5. **结构树构建**：按父子关系构建树，计算置信度

## Agent 修正层 (Agent)

### ContextAwareAgent

触发条件：`confidence < CONFIDENCE_THRESHOLD`（默认 0.75）

修正流程：
1. **层级回溯**：向上遍历父节点，确认层级一致性
2. **嵌套自检**：兄弟节点间层级是否互斥
3. **上下文重判**：将周围 10 个 block 的上下文一起发给 LLM 重新判断

## 数据不可变性

所有模型均采用 Pydantic v2 不可变模式：

```python
class Block(BaseModel):
    model_config = ConfigDict(frozen=True)  # 不可变

# 更新操作返回新实例
new_block = block.model_copy(update={"text": "new text"})
# 原 block 保持不变
```

## 配置管理

所有配置通过环境变量管理，优先级：
```
LLMConfig 参数 > .env > 环境变量 > 默认值
```