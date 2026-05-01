# CLAUDE.md — kimi-fabao 项目开发指南

> 本文件为 Claude Code AI 助手的项目级指令。人类开发者请参考 README.md。

## 项目概述

**kimi-fabao** — 基于 LLM 的智能文档结构识别引擎。

### 核心用途
从 PDF / Word（含修订痕迹）中自动识别章节 → 条 → 款 → 项的嵌套层级结构，输出结构化 JSON 与审阅报告，专为法务合同审阅场景设计。

### 技术栈
- **解析层**: PyMuPDF (PDF), python-docx + lxml (Word + 修订追踪 w:ins/w:del)
- **识别层**: LLM (Claude/Kimi Code Anthropic 兼容端点) + 规则混合策略
- **数据验证**: Pydantic v2
- **核心模型**: 不可变设计（所有更新返回新实例，不修改原对象）

## 核心模型

```
Document (顶层，含 blocks[] + sections[])
  └─ Block (最小单元，含 text + visual + revision + inferred_level)
  └─ Section (嵌套树，含 level + confidence + risk_tags[])
```

### 关键设计原则
1. **修订信息完整保留**: `deleted_text` 字段记录被删内容，供审阅对比
2. **置信度标注**: 每条结构判断带 `confidence`（法务复核优先关注 <0.75 的区域）
3. **RAG-ready**: `heading_path` 记录父标题链，`block.id` 精确溯源
4. **不可变数据模型**: 所有更新返回新实例，不修改原对象
5. **无 API Key 硬编码**: 统一走 `.env` / 环境变量

## 目录结构

```
src/kimi_fabao/
├── parsers/           文档解析层（PDF / DOCX，含修订追踪）
├── core/              数据模型（Block / Section / Document）
├── extractors/        结构提取（规则 + LLM 混合）
├── agent/             Agent 修正层（层级回溯、嵌套自检）
├── prompts/           Prompt 工程（few-shot 模板）
├── utils/             工具函数（分块、文本处理）
├── output/            输出（Markdown / HTML 审阅报告）
└── main.py            CLI 入口
```

## 开发规范

### 强制要求
- **禁止硬编码 API Key**（走 .env / 环境变量）
- **禁止在源代码中硬编码业务逻辑**（走 configs/ 或环境变量）
- **单元测试覆盖率目标 ≥ 80%**
- **新功能必须先写测试（TDD）**
- **禁止在代码中硬编码中文合同编号格式**（用正则 + LLM 双层识别）

### LLM 调用原则
- 调试用 Kimi Code（Claude Sonnet 4，Anthropic 兼容端点）
- 生产降成本可用 Haiku（轻量任务）
- 规则模式作为 fallback（无 API Key 时）
- 长文档用滑窗分块 + 重叠合并，避免截断

### Prompt 工程
- 结构识别用 few-shot（提供 3-5 个示例合同）
- 修订感知：给 LLM 看 `deleted_text` 字段
- 风险标签：注入风险条款的 few-shot 示例
- 详细参考: `docs/prompt-tuning.md`

## 模型配置

| 环境变量 | 说明 |
|----------|------|
| `LLM_PROVIDER` | `kimi_coding`（推荐）/ `anthropic` / `openai` |
| `LLM_BASE_URL` | Kimi Code 端点: `https://api.kimi.com/coding/` |
| `KIMI_CODE_API_KEY` | Kimi Code 会员 Key |
| `ANTHROPIC_API_KEY` | 标准 Anthropic Key |
| `DEFAULT_MODEL` | 默认模型 |
| `CONFIDENCE_THRESHOLD` | 低于此值触发 Agent 重判（默认 0.75） |
| `SLIDING_WINDOW_SIZE` | 滑窗每次处理的文本块数（默认 40） |

## 命名规范

| 场景 | 规范 |
|------|------|
| 变量和函数 | `camelCase` |
| 类名 / 接口 / Pydantic 模型 | `PascalCase` |
| 常量 | `UPPER_SNAKE_CASE` |
| 文件名 | `snake_case.py` |
| 私有方法 | `_leading_underscore` |

## 测试规范

- 所有新功能必须先写测试（Arrange-Act-Assert 结构）
- 目标覆盖率 ≥ 80%
- 测试命名：`test_<功能>_<行为>`（如 `test_returns_empty_when_no_markets_match`）
- 单元测试用 mock，避免真实 API 调用
- 集成测试用于 Parser + Extractor 端到端流程

## 提交规范

提交消息格式：
```
<type>: <描述>

<可选详细正文>
```

类型：`feat` / `fix` / `refactor` / `docs` / `test` / `chore` / `perf`

## 快速命令

```bash
# 安装依赖
pip install -e ".[dev]"

# 运行测试
pytest tests/unit/ -v --cov=src/kimi_fabao --cov-report=term-missing

# 代码检查
ruff check src/
mypy src/

# 运行集成测试
pytest tests/integration/ -v

# 调试单个合同
python -m kimi_fabao contract.docx --debug

# 测试 LLM 配置
python scripts/test_kimi_structure.py
```