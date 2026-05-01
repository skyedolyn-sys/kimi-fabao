# Prompt 调优指南

> 如何针对不同类型合同定制 Prompt，提升结构识别准确率。

## 概述

kimi-fabao 的结构识别效果高度依赖 Prompt 质量。本指南涵盖：
1. Prompt 结构解析
2. Few-shot 示例优化
3. 风险标签注入
4. 修订文档处理
5. 不同合同类型的最佳实践

## Prompt 结构

```
System Prompt:
  角色设定（法律文档结构专家）
  任务描述（结构识别规则）
  输出格式（JSON Schema）

User Prompt:
  文档元信息（当前窗口 / 总窗口数）
  修订信息说明（如果适用）
  Few-shot 示例（1-3 个）
  待识别文本块序列
```

## Few-shot 示例优化

### 原则

1. **同类合同示例**：示例合同类型与待处理合同越接近越好
2. **3-5 个示例**：太少缺乏模式学习，太多浪费 token
3. **覆盖边界情况**：包含特殊编号格式、嵌套层级、混合语言
4. **标注置信度**：示例中标注边界情况的置信度来源

### 示例格式

```json
{
  "example_contract_type": "中国劳动合同",
  "examples": [
    {
      "input": "第一章 劳动合同期限\n第一条 劳动合同期限为三年。\n(1) 试用期三个月。",
      "expected_output": {
        "structure": [
          {"level": 1, "title": "第一章 劳动合同期限", "confidence": 0.98},
          {"level": 2, "title": "第一条 劳动合同期限为三年", "confidence": 0.95},
          {"level": 3, "title": "(1) 试用期三个月", "confidence": 0.92}
        ]
      }
    }
  ]
}
```

## 不同合同类型的 Prompt 策略

### 1. 中国法律合同

特征：
- "第X条" 编号固定
- "甲方/乙方" 当事人
- 层级：章 → 条 → 款 → 项

Prompt 重点：
```python
CHAPTER_PATTERNS = [
    r"第[一二三四五六七八九十百千零\d]+[章节篇部]",
    r"CHAPTER\s+\d+",
]
ARTICLE_PATTERNS = [
    r"第[一二三四五六七八九十百千零\d]+条",
    r"第\d+条",
    r"Article\s+\d+",
]
```

### 2. 英文合同（国际合同）

特征：
- "ARTICLE I" / "Section 1" / "Clause 1.1"
- 可能有交叉引用（"as set forth in Article 3"）
- 注释或定义列表

Prompt 重点：
- 启用交叉引用解析
- 识别定义条款（Definitions）作为特殊 section
- 处理 "hereinafter" / "herein" 等法律用语

### 3. 带修订痕迹的合同

Prompt 重点：
```python
# System prompt 中注入修订处理说明
REVISION_INSTRUCTION = """
【修订追踪模式】
- w:ins 标记：显示为新文本，标注 [INSERTED by {author} on {date}]
- w:del 标记：被删内容不显示，但在 JSON 的 deleted_text 字段保留
- 分析时同时考虑插入和删除内容对结构的影响
"""
```

### 4. 混合语言合同（中英双语）

特征：
- 条款编号可能不一致
- 中文为准，英文为参考
- 标题格式不统一

Prompt 重点：
- 指定以哪个语言版本为准
- 识别中英编号对应关系
- 处理标题不匹配情况

## 风险标签注入

### 默认风险标签

```python
RISK_TAGS = {
    "违约金条款": ["违约金", "赔偿", "补偿"],
    "竞业限制": ["竞业", "竞争限制", "non-compete"],
    "连带责任": ["连带", "joint and several"],
    "保密义务": ["保密", "confidential", "机密"],
    "单方解除权": ["单方解除", "随时终止", "terminate at will"],
    "不可抗力": ["不可抗力", "force majeure"],
    "知识产权归属": ["知识产权", "IP归属", "版权"],
}
```

### 自定义风险标签

```python
# 在 .env 或 config 中配置
CUSTOM_RISK_TAGS={
    "数据出境": ["数据出境", "跨境传输", "向境外提供"],
    "个人信息处理": ["个人信息", "隐私政策"],
    "反商业贿赂": ["反商业贿赂", "反腐败"],
}
```

## 调参建议

| 问题 | 调整项 | 建议值 |
|------|--------|--------|
| 识别漏掉小条款 | `CONFIDENCE_THRESHOLD` | 降低到 0.6 |
| 过度拆分（每行都识别为标题） | 修正正则规则 | 增加最小字符限制 |
| 长句被错误拆开 | `SLIDING_WINDOW_OVERLAP` | 从 8 增加到 15 |
| 编号格式识别不准 | 补充 few-shot 示例 | 增加同类型示例 |
| 修订文档结构错乱 | 增加修订 few-shot | 专门增加 1-2 个修订示例 |

## Prompt 版本管理

推荐用版本化 Prompt 模板：

```
prompts/
├── v1_legal_cn.yaml       # 中文法律合同（基础版）
├── v2_legal_cn.yaml       # 中文法律合同（增强版）
├── v1_legal_en.yaml       # 英文法律合同
└── v3_legal_cn_track.yaml # 中文法律合同 + 修订追踪
```

```python
# 加载指定版本 Prompt
from kimi_fabao.prompts import load_prompt_template

prompt = load_prompt_template("v3_legal_cn_track")
```

## 评估 Prompt 效果

### 基准测试

```python
from kimi_fabao.evaluator import benchmark

# 在测试集上评估
results = benchmark(
    prompt_version="v3_legal_cn_track",
    test_corpus="tests/fixtures/legal_corpus/",
    metrics=["accuracy", "precision", "recall", "f1"]
)
print(f"Level-1 F1: {results['level_1_f1']:.2%}")
print(f"Level-2 F1: {results['level_2_f1']:.2%}")
print(f"Overall:    {results['overall_f1']:.2%}")
```

### 快速迭代

```bash
# 1. 准备测试合同（3-5 份代表性合同）
cp test_samples/*.pdf tests/fixtures/benchmark/

# 2. 运行评估
python -m kimi_fabao.evaluator benchmark --verbose

# 3. 查看详细报告
open eval_results/report.html
```

## 调试 Prompt

```bash
# 开启 DEBUG 模式，查看 LLM 原始输出
python -m kimi_fabao contract.pdf --debug --output debug_output.json

# 查看日志文件
tail -f logs/kimi_fabao.log
```

DEBUG 输出包含：
- 每批 LLM 调用的输入 Prompt（完整）
- 每批 LLM 调用的原始输出
- 每个 block 的置信度来源分析