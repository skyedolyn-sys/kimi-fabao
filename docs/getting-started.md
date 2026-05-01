# 快速入门

> 从零开始运行 kimi-fabao，完整流程演示。

## 前置要求

- Python 3.11+
- Kimi Code 会员账号（或标准 Anthropic API Key）

## 安装

### 方式一：从 pip 安装

```bash
pip install kimi-fabao
```

### 方式二：从源码安装

```bash
git clone https://github.com/yourname/kimi-fabao.git
cd kimi-fabao
pip install -e .
```

## 环境配置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env，填入你的 API Key
nano .env
```

**Kimi Code 会员配置（推荐）**：

```bash
LLM_PROVIDER=kimi_coding
LLM_BASE_URL=https://api.kimi.com/coding/
KIMI_CODE_API_KEY=sk-kimi-your-key-here
DEFAULT_MODEL=claude-sonnet-4-20250514
```

**标准 Anthropic API 配置**：

```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-your-key-here
DEFAULT_MODEL=claude-sonnet-4-20250514
```

## 快速开始

### 命令行使用

```bash
# 解析 PDF
python -m kimi_fabao input.pdf

# 解析 Word（含修订痕迹）
python -m kimi_fabao contract_tracked_changes.docx

# 指定输出文件
python -m kimi_fabao contract.docx -o result.json

# 输出为 JSON（默认）
python -m kimi_fabao contract.pdf --output json --out result.json
```

### Python API

```python
from kimi_fabao import DocumentProcessor

processor = DocumentProcessor()

# 解析合同
doc = processor.parse("contract.pdf")

# 查看结构
for section in doc.sections:
    indent = "  " * section.level
    confidence_bar = "█" * int(section.confidence * 20) + "░" * (20 - int(section.confidence * 20))
    print(f"{indent}├─ {section.title} [{confidence_bar}] {section.confidence:.0%}")
```

### 完整工作流示例

```python
from kimi_fabao.parsers import UnifiedParser
from kimi_fabao.extractors import LLMExtractor
from kimi_fabao.extractors.llm_extractor import LLMConfig
from kimi_fabao.output import to_markdown

# 1. 解析文件
parser = UnifiedParser()
doc = parser.parse("contract.pdf")

# 2. 配置 LLM
config = LLMConfig(
    provider="kimi_coding",
    base_url="https://api.kimi.com/coding/",
    api_key="sk-kimi-your-key-here",
    model="claude-sonnet-4-20250514",
    max_tokens_per_call=8000,
    temperature=0.0,
)
extractor = LLMExtractor(config)

# 3. 提取结构
sections = extractor.extract(doc)

# 4. 导出审阅报告
md_report = to_markdown(sections, doc_id=doc.id)
print(md_report)
```

## 工作原理

```
文件 → Parser（文本块 + 视觉特征）
     → Extractor（规则预识别 → LLM 滑窗提取 → 结构树）
     → Agent（层级回溯 → 嵌套自检 → 上下文重判）
     → 输出（JSON / Markdown / HTML）
```

## 常见问题

### Q: 识别准确率不理想怎么办？

1. 调整 `SLIDING_WINDOW_SIZE`（增大窗口捕获更多上下文）
2. 降低 `CONFIDENCE_THRESHOLD`（触发更多 Agent 重判）
3. 参考 `docs/prompt-tuning.md` 调整 few-shot 示例

### Q: 长合同超出 Token 限制？

- 确保 `MAX_TOKENS_PER_CALL=8000`
- 减小 `SLIDING_WINDOW_SIZE` 到 20-30 块

### Q: 修订文档识别失败？

- 确认 `.docx` 文件开启了"修订追踪"（Track Changes）
- 检查 `w:ins` / `w:del` XML 标记是否存在

### Q: 无网络环境如何使用？

- 设置 `HYBRID_MODE_FALLBACK=true` 使用纯规则模式（不调用 LLM）
- 规则模式基于字体大小 + 编号正则，准确率降低但无需网络