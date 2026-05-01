#!/usr/bin/env python3
"""
NDA 结构识别测试脚本
使用 cc-nda-review-demo.md 中的 NDA 合同进行结构识别演示

用法：
    PYTHONPATH=src python3 scripts/test_nda_structure.py

如设置了 API key，会真实调用 LLM：
    ANTHROPIC_API_KEY=sk-... PYTHONPATH=src python3 scripts/test_nda_structure.py
"""

import json
import sys
import os
from typing import Optional

# ── NDA 合同原文（来自 cc-nda-review-demo.md）──────────────────────────────
NDA_CONTRACT = """
机密信息保护协议

甲方：蓝图科技有限公司
乙方：远见数据有限公司
签署日期：2026 年 4 月 20 日

第一条 定义

1.1 "机密信息" 指在本协议签订后，甲方向乙方披露的、与甲方业务相关的所有信息，包括但不限于技术资料、商业计划、客户名单、财务数据、产品原型、API 文档及接口规范，无论以书面、口头、电子或其他形式披露。

1.2 "机密信息" 不包括以下信息：
    (a) 已进入公共领域的信息（非因乙方违反本协议所致）；
    (b) 乙方在收到甲方信息前已合法拥有的信息；
    (c) 乙方从无保密义务的第三方合法获取的信息；
    (d) 乙方独立开发的信息，不依赖甲方披露内容。

第二条 保密义务

2.1 乙方应对甲方的机密信息承担保密义务，采取不低于对自身同等机密信息的保护标准，且不低于合理的保护措施。

2.2 乙方仅可将机密信息用于评估潜在合作之目的，不得用于任何其他目的。未经甲方书面同意，乙方不得向任何第三方披露机密信息。

2.3 乙方可以向其雇员或承包商披露机密信息，但应确保该等人员受到与本协议同等或更严格的保密约束。

第三条 保密期限

本协议自签署之日起生效，保密义务自生效之日起持续【三（3）年】。

第四条 归还与销毁

4.1 在甲方提出要求时，或在本协议终止后三十（30）日内，乙方应：
    (a) 向甲方归还所有包含甲方机密信息的材料；或
    (b) 应甲方要求，销毁所有包含甲方机密信息的材料，并向甲方提供书面证明。

4.2 上述义务不适用于依法保留的材料，但该等信息仍受本协议约束。

第五条 免责声明

5.1 甲方不对机密信息的准确性、完整性或实用性作出任何明示或默示的保证。甲方不对因使用机密信息而产生的任何直接或间接损失承担责任。

5.2 乙方理解并同意，披露机密信息不构成甲方对乙方的任何许可或授权。

第六条 救济措施

乙方承认，违反本协议可能导致甲方遭受不可挽回的损害，且金钱赔偿可能不足以弥补该等损害。因此，乙方同意，在发生争议时，甲方有权寻求衡平法上的救济，而无需提供保证金或其他担保。

第七条 争议解决

本协议受中华人民共和国法律管辖。因本协议产生的任何争议，应提交【甲方所在地】有管辖权的人民法院诉讼解决。

第八条 其他

8.1 本协议构成双方就本事项的完整协议，取代双方此前就该事项的所有口头或书面沟通。

8.2 未经双方书面签署，本协议不得被修改或终止。

8.3 如本协议任何条款被认定为无效或不可执行，其余条款仍具有法律效力。

8.4 本协议以中文书就，中英文本如有歧义，以中文本为准。
""".strip()


def parse_nda_into_blocks(text: str) -> list:
    """
    将 NDA 文本解析为 Block 列表。

    简化实现：按行分割，手动标注标题行的视觉特征。
    真实场景中，kimi_fabao.extractors 会从 PDF/DOCX 中提取这些信息。
    """
    from kimi_fabao.core.models import Block, VisualFeatures, RevisionInfo

    lines = [l.rstrip() for l in text.split('\n') if l.strip()]

    blocks = []
    for i, line in enumerate(lines):
        block_id = f"nda-b{i:03d}"
        visual = VisualFeatures(source_index=i)

        # ── 标题识别（简化规则，实际由 LLM 完成）──────────
        if line in ("机密信息保护协议",) or line.startswith("甲方：") or line.startswith("乙方：") or line.startswith("签署日期："):
            # 文件头 / 当事人信息
            visual = VisualFeatures(font_size=12.0, is_bold=True, indentation=0.0, source_index=i)
        elif line.startswith("第") and ("条" in line) and len(line) < 20:
            # 条款标题：如 "第一条 定义"
            visual = VisualFeatures(font_size=12.0, is_bold=True, indentation=0.0, source_index=i)
        elif line.startswith("第") and ("章" in line):
            # 章标题
            visual = VisualFeatures(font_size=14.0, is_bold=True, indentation=0.0, source_index=i)
        elif line and line[0].isdigit() and "." in line[:4]:
            # 款项标题：如 "1.1 " "2.1 "
            visual = VisualFeatures(font_size=11.0, is_bold=False, indentation=0.0, source_index=i)
        elif line and line[0] == "(" and line[1].isalpha():
            # 子款项：如 "(a) " "(b) "
            visual = VisualFeatures(font_size=10.5, is_bold=False, indentation=20.0, source_index=i)
        else:
            visual = VisualFeatures(font_size=10.5, is_bold=False, indentation=0.0, source_index=i)

        block = Block(
            id=block_id,
            text=line,
            raw_text=line,
            deleted_text="",
            visual=visual,
            revision=RevisionInfo(),
        )
        blocks.append(block)

    return blocks


def print_separator(title: str):
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print('=' * 70)


def demo_serialization():
    """演示 1：块序列化"""
    print_separator("演示 1：块序列化 (serialize_blocks)")

    blocks = parse_nda_into_blocks(NDA_CONTRACT)
    print(f"\n共 {len(blocks)} 个文本块\n")

    from kimi_fabao.prompts import serialize_blocks

    # 序列化全部块
    serialized = serialize_blocks(blocks)
    print(serialized)

    return blocks


def demo_prompt_building(blocks: list):
    """演示 2：Prompt 构建"""
    print_separator("演示 2：Prompt 构建 (build_section_prompt)")

    from kimi_fabao.prompts import serialize_blocks, build_section_prompt

    serialized = serialize_blocks(blocks)
    system, user = build_section_prompt(
        serialized,
        window_idx=1,
        total_windows=1,
        has_revisions=False,
        few_shot=True,
    )

    print("\n── System Prompt（节选） ─────────────────────────────")
    print(system[:1500])
    print("...")

    print("\n── User Prompt（节选） ──────────────────────────────")
    print(user[:2000])
    print("...")


def demo_expected_output():
    """演示 3：预期结构输出（人工验证用）"""
    print_separator("演示 3：预期结构输出（人工对照 NDA 验证）")

    # 这是人工基于 NDA 内容预设的"正确答案"
    # 用于验证 LLM 输出的准确性
    expected = {
        "sections": [
            {
                "index": 0,
                "level": 1,
                "role": "title",
                "heading": "机密信息保护协议",
                "heading_clean": "机密信息保护协议",
                "content": "甲方：蓝图科技有限公司\n乙方：远见数据有限公司\n签署日期：2026 年 4 月 20 日",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 1,
                "level": 2,
                "role": "article",
                "heading": "第一条 定义",
                "heading_clean": "定义",
                "content": "",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 2,
                "level": 3,
                "role": "clause",
                "heading": "1.1",
                "heading_clean": "",
                "content": "\"机密信息\" 指在本协议签订后，甲方向乙方披露的...无论以书面、口头、电子或其他形式披露。",
                "confidence": 0.95,
                "risk_tags": ["vague_language"],
                "notes": "\"包括但不限于...任何形式\"措辞极宽，含vague_language",
            },
            {
                "index": 3,
                "level": 3,
                "role": "clause",
                "heading": "1.2",
                "heading_clean": "",
                "content": "\"机密信息\" 不包括以下信息：...",
                "confidence": 0.93,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 4,
                "level": 4,
                "role": "sub_clause",
                "heading": "(a)",
                "heading_clean": "",
                "content": "已进入公共领域的信息...",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 5,
                "level": 4,
                "role": "sub_clause",
                "heading": "(b)",
                "heading_clean": "",
                "content": "乙方在收到甲方信息前已合法拥有的信息",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 6,
                "level": 4,
                "role": "sub_clause",
                "heading": "(c)",
                "heading_clean": "",
                "content": "乙方从无保密义务的第三方合法获取的信息",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 7,
                "level": 4,
                "role": "sub_clause",
                "heading": "(d)",
                "heading_clean": "",
                "content": "乙方独立开发的信息，不依赖甲方披露内容",
                "confidence": 0.88,
                "risk_tags": ["vague_language"],
                "notes": "\"不依赖\"难以举证，建议要求保留独立开发记录",
            },
            {
                "index": 8,
                "level": 2,
                "role": "article",
                "heading": "第二条 保密义务",
                "heading_clean": "保密义务",
                "content": "",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 9,
                "level": 3,
                "role": "clause",
                "heading": "2.1",
                "heading_clean": "",
                "content": "乙方应对甲方的机密信息承担保密义务...",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 10,
                "level": 3,
                "role": "clause",
                "heading": "2.2",
                "heading_clean": "",
                "content": "乙方仅可将机密信息用于评估潜在合作之目的...",
                "confidence": 0.93,
                "risk_tags": ["vague_language"],
                "notes": "\"评估潜在合作之目的\"未量化",
            },
            {
                "index": 11,
                "level": 3,
                "role": "clause",
                "heading": "2.3",
                "heading_clean": "",
                "content": "乙方可以向其雇员或承包商披露...",
                "confidence": 0.90,
                "risk_tags": ["confidentiality"],
                "notes": "未限制分包商，confidentiality风险：向承包商披露范围过宽",
            },
            {
                "index": 12,
                "level": 2,
                "role": "article",
                "heading": "第三条 保密期限",
                "heading_clean": "保密期限",
                "content": "本协议自签署之日起生效，保密义务自生效之日起持续【三（3）年】。",
                "confidence": 0.92,
                "risk_tags": ["auto_renewal"],
                "notes": "保密期限仅3年，短于行业惯例（通常5年）",
            },
            {
                "index": 13,
                "level": 2,
                "role": "article",
                "heading": "第四条 归还与销毁",
                "heading_clean": "归还与销毁",
                "content": "",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 14,
                "level": 3,
                "role": "clause",
                "heading": "4.1",
                "heading_clean": "",
                "content": "在甲方提出要求时，或在本协议终止后三十（30）日内，乙方应：...",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 15,
                "level": 4,
                "role": "sub_clause",
                "heading": "(a)",
                "heading_clean": "",
                "content": "向甲方归还所有包含甲方机密信息的材料",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 16,
                "level": 4,
                "role": "sub_clause",
                "heading": "(b)",
                "heading_clean": "",
                "content": "应甲方要求，销毁所有包含甲方机密信息的材料，并向甲方提供书面证明",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 17,
                "level": 3,
                "role": "clause",
                "heading": "4.2",
                "heading_clean": "",
                "content": "上述义务不适用于依法保留的材料，但该等信息仍受本协议约束。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 18,
                "level": 2,
                "role": "article",
                "heading": "第五条 免责声明",
                "heading_clean": "免责声明",
                "content": "",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 19,
                "level": 3,
                "role": "clause",
                "heading": "5.1",
                "heading_clean": "",
                "content": "甲方不对机密信息的准确性、完整性或实用性作出任何明示或默示的保证...",
                "confidence": 0.95,
                "risk_tags": ["exemption_clause"],
                "notes": "免责条款，含间接损失排除",
            },
            {
                "index": 20,
                "level": 3,
                "role": "clause",
                "heading": "5.2",
                "heading_clean": "",
                "content": "乙方理解并同意，披露机密信息不构成甲方对乙方的任何许可或授权。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 21,
                "level": 2,
                "role": "article",
                "heading": "第六条 救济措施",
                "heading_clean": "救济措施",
                "content": "乙方承认，违反本协议可能导致甲方遭受不可挽回的损害...",
                "confidence": 0.95,
                "risk_tags": ["penalty"],
                "notes": "含衡平法救济/禁令条款",
            },
            {
                "index": 22,
                "level": 2,
                "role": "article",
                "heading": "第七条 争议解决",
                "heading_clean": "争议解决",
                "content": "本协议受中华人民共和国法律管辖。因本协议产生的任何争议，应提交【甲方所在地】有管辖权的人民法院诉讼解决。",
                "confidence": 0.92,
                "risk_tags": ["vague_language"],
                "notes": "争议解决绑定甲方所在地，存在地缘偏见风险",
            },
            {
                "index": 23,
                "level": 2,
                "role": "article",
                "heading": "第八条 其他",
                "heading_clean": "其他",
                "content": "",
                "confidence": 0.98,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 24,
                "level": 3,
                "role": "clause",
                "heading": "8.1",
                "heading_clean": "",
                "content": "本协议构成双方就本事项的完整协议，取代双方此前就该事项的所有口头或书面沟通。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 25,
                "level": 3,
                "role": "clause",
                "heading": "8.2",
                "heading_clean": "",
                "content": "未经双方书面签署，本协议不得被修改或终止。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 26,
                "level": 3,
                "role": "clause",
                "heading": "8.3",
                "heading_clean": "",
                "content": "如本协议任何条款被认定为无效或不可执行，其余条款仍具有法律效力。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
            {
                "index": 27,
                "level": 3,
                "role": "clause",
                "heading": "8.4",
                "heading_clean": "",
                "content": "本协议以中文书就，中英文本如有歧义，以中文本为准。",
                "confidence": 0.95,
                "risk_tags": [],
                "notes": "",
            },
        ]
    }

    # 统计
    risk_count = sum(1 for s in expected["sections"] if s["risk_tags"])
    print(f"\n预期识别结果：{len(expected['sections'])} 个 section\n")
    print(f"风险标签统计：{risk_count} 个含风险标签的块\n")

    print("── 层级分布 ───────────────────────────────")
    level_roles: dict = {}
    for s in expected["sections"]:
        key = f"level={s['level']} {s['role']}"
        level_roles[key] = level_roles.get(key, 0) + 1
    for k, v in sorted(level_roles.items()):
        print(f"  {k}: {v} 个")

    print("\n── 含风险标签的块 ──────────────────────────")
    for s in expected["sections"]:
        if s["risk_tags"]:
            print(f"  [{s['index']:2d}] {s['heading'] or s['content'][:30]:<30s} → {s['risk_tags']}")
            if s["notes"]:
                print(f"       notes: {s['notes']}")

    print("\n── 完整 JSON ───────────────────────────────")
    print(json.dumps(expected, ensure_ascii=False, indent=2))

    return expected


async def demo_llm_call(blocks: list) -> Optional[dict]:
    """演示 4：真实 LLM 调用（需设置 API key）"""
    print_separator("演示 4：LLM 结构识别")

    api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY_2")
    if not api_key:
        print("\n[跳过] 未设置 ANTHROPIC_API_KEY，跳过真实 LLM 调用")
        print("       设置后重试：export ANTHROPIC_API_KEY=sk-ant-...")
        return None

    try:
        from anthropic import Anthropic
        from kimi_fabao.prompts import serialize_blocks, build_section_prompt
    except ImportError:
        print("[跳过] 请安装 anthropic: pip install anthropic")
        return None

    client = Anthropic(api_key=api_key)
    serialized = serialize_blocks(blocks)
    system, user = build_section_prompt(
        serialized,
        window_idx=1,
        total_windows=1,
        has_revisions=False,
        few_shot=True,
    )

    print("\n正在调用 LLM（可能需要 10-30 秒）...")

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    raw_text = response.content[0].text

    # 提取 JSON
    try:
        # 尝试从 markdown 代码块中提取
        if "```json" in raw_text:
            start = raw_text.index("```json") + 7
            end = raw_text.index("```", start)
            json_str = raw_text[start:end].strip()
        elif "```" in raw_text:
            start = raw_text.index("```") + 3
            end = raw_text.index("```", start)
            json_str = raw_text[start:end].strip()
        else:
            json_str = raw_text.strip()

        result = json.loads(json_str)
        print(f"\nLLM 识别了 {len(result.get('sections', []))} 个 section")
        return result
    except json.JSONDecodeError as e:
        print(f"\n[警告] LLM 输出不是有效 JSON: {e}")
        print("\n原始输出:")
        print(raw_text[:2000])
        return None


def main():
    print("╔══════════════════════════════════════════════════════════╗")
    print("║       NDA 结构识别测试 — cc-nda-review-demo.md          ║")
    print("╚══════════════════════════════════════════════════════════╝")

    # 演示 1：块解析与序列化
    blocks = demo_serialization()

    # 演示 2：Prompt 构建
    demo_prompt_building(blocks)

    # 演示 3：预期结构（人工验证参考）
    expected = demo_expected_output()

    # 演示 4：真实 LLM 调用
    import asyncio
    llm_result = asyncio.run(demo_llm_call(blocks))

    if llm_result:
        print_separator("LLM 输出 vs 预期结构 对比")
        print("\nLLM 识别结果：")
        print(json.dumps(llm_result, ensure_ascii=False, indent=2)[:3000])

        # 简单比对
        llm_sections = llm_result.get("sections", [])
        exp_sections = expected.get("sections", [])
        print(f"\n── 比对结果 ───────────────────────────────")
        print(f"  LLM 识别 section 数: {len(llm_sections)}")
        print(f"  预期 section 数:     {len(exp_sections)}")
        print(f"  差异: {abs(len(llm_sections) - len(exp_sections))}")

        # 层级对比
        llm_levels = [s.get("level") for s in llm_sections]
        exp_levels = [s.get("level") for s in exp_sections]
        match = sum(1 for a, b in zip(llm_levels, exp_levels) if a == b)
        print(f"  层级匹配数（按顺序）: {match}/{min(len(llm_levels), len(exp_levels))}")

    print("\n\n" + "=" * 70)
    print("  测试完成")
    print("=" * 70)
    print("\n下一步：")
    print("  1. 审查上方 Prompt 内容，评估是否需要调整")
    print("  2. 对照预期结构，验证识别方向是否正确")
    print("  3. 设置 ANTHROPIC_API_KEY 后重试，查看真实 LLM 输出")
    print("  4. 提供更多样本（不同类型合同），迭代 Prompt")


if __name__ == "__main__":
    main()
