#!/usr/bin/env python3
"""
AI 领域双周研究汇报 PDF — Kimi API 结构识别测试
使用 Moonshot AI (Kimi) API via OpenAI 兼容端点。

用法：
    KIMI_API_KEY=sk-kimi-... python3 scripts/test_kimi_structure.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# ── API 配置 ────────────────────────────────────────────────────────────────
KIMI_API_KEY = os.environ.get("KIMI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or ""
# Kimi Code 会员 key（Anthropic 兼容端点）
KIMI_BASE_URL = "https://api.kimi.com/coding/"
# 使用 Claude Sonnet 模型（Kimi Code 平台支持）
KIMI_MODEL = "claude-sonnet-4-20250514"


# ── PDF 提取（与 test_pdf_structure.py 相同）─────────────────────────────────
def extract_pdf_blocks(pdf_path: str):
    import fitz

    doc = fitz.open(pdf_path)
    blocks = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        raw_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

        for block in raw_dict["blocks"]:
            if block["type"] != 0:
                continue
            for line in block["lines"]:
                for span in line["spans"]:
                    text = span["text"].strip()
                    if not text:
                        continue
                    font_name = span.get("font", "")
                    font_size = span.get("size", 10.5)
                    bbox = span["bbox"]
                    x0 = bbox[0]

                    is_bold = "Bold" in font_name or "bold" in font_name
                    is_italic = "Italic" in font_name or "Oblique" in font_name

                    block_id = f"pdf-p{page_num+1}-{len(blocks):03d}"
                    blocks.append({
                        "id": block_id,
                        "text": text,
                        "raw_text": text,
                        "deleted_text": "",
                        "page": page_num + 1,
                        "y0": round(bbox[1], 1),
                        "font_size": round(font_size, 1),
                        "font_name": font_name,
                        "is_bold": is_bold,
                        "is_italic": is_italic,
                        "x0": round(x0, 1),
                        "visual": None,
                    })

    doc.close()
    return blocks


def build_blocks_with_visual_features(pdf_blocks: list, page_width: float = 595.0):
    from collections import Counter
    from kimi_fabao.core.models import Block, VisualFeatures, RevisionInfo

    if not pdf_blocks:
        return []

    all_sizes = [b["font_size"] for b in pdf_blocks]
    size_counts = Counter(all_sizes)
    common_size = size_counts.most_common(1)[0][0]

    # 跳过单独的 bullet 符号，找真实正文基准 x0
    non_bullet_blocks = [
        b for b in pdf_blocks
        if b["text"].strip() not in ("●", "•", "○", "·", "∗", "*", "–", "—", "－", "“", "”", "‘", "’")
        and len(b["text"].strip()) > 1
    ]
    base_x0 = min(b["x0"] for b in non_bullet_blocks) if non_bullet_blocks else 72.0

    result = []

    for b in pdf_blocks:
        indent_pts = max(0.0, round(b["x0"] - base_x0, 1))

        visual = VisualFeatures(
            font_size=b["font_size"],
            is_bold=b["is_bold"],
            is_italic=b["is_italic"],
            indentation=indent_pts,
            page_number=b["page"],
        )

        block = Block(
            id=b["id"],
            text=b["text"],
            raw_text=b["raw_text"],
            deleted_text="",
            visual=visual,
            revision=RevisionInfo(),
            _page=b["page"],
            _y0=b["y0"],
        )
        result.append(block)

    return result


def print_summary(blocks: list):
    """打印摘要"""
    from collections import Counter

    print("\n── PDF 文本块摘要 ─────────────────────────────────────")
    print(f"总块数: {len(blocks)}")

    pages = set(getattr(b, "_page", 0) for b in blocks)
    print(f"页数: {len(pages)}")

    size_counts = Counter(b.visual.font_size for b in blocks if b.visual)
    print(f"字号分布: {dict(sorted(size_counts.items()))}")

    bold_blocks = [b for b in blocks if b.visual and b.visual.is_bold]
    print(f"加粗块数: {len(bold_blocks)}")

    # 按页显示标题块
    by_page: dict = {}
    for b in blocks:
        p = getattr(b, "_page", 0)
        by_page.setdefault(p, []).append(b)

    for page_num in sorted(by_page.keys()):
        page_blocks = by_page[page_num]
        # 找加粗/大字号块（潜在标题）
        titles = [
            b for b in page_blocks
            if b.visual and (b.visual.is_bold or b.visual.font_size >= 12)
        ]
        if titles:
            print(f"\n  第{page_num}页 标题/粗体块 ({len(titles)}个):")
            for t in titles[:10]:
                text = t.text[:60]
                print(f"    ★ {text}")


def call_kimi(system_prompt: str, user_prompt: str) -> str:
    """调用 Kimi API (Anthropic 兼容端点 via Claude Sonnet)"""
    import anthropic

    if not KIMI_API_KEY:
        raise RuntimeError("未设置 KIMI_API_KEY 环境变量")

    client = anthropic.Anthropic(
        api_key=KIMI_API_KEY,
        base_url=KIMI_BASE_URL,
    )

    print(f"\n[调用 Kimi Code API] 模型: {KIMI_MODEL}")
    print(f"  Endpoint: {KIMI_BASE_URL}")
    print(f"  System prompt 长度: {len(system_prompt)} chars")
    print(f"  User prompt 长度: {len(user_prompt)} chars")

    import time
    start = time.time()

    response = client.messages.create(
        model=KIMI_MODEL,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )

    elapsed = time.time() - start
    raw_text = response.content[0].text
    print(f"  耗时: {elapsed:.1f}s, 输出: {len(raw_text)} chars")
    print(f"  Token 使用: in={response.usage.input_tokens}, out={response.usage.output_tokens}")

    return raw_text


def extract_json(text: str) -> dict | None:
    """从 LLM 输出中提取 JSON"""
    import json

    text = text.strip()

    # 尝试从代码块中提取
    for marker in ["```json\n", "```json", "```\n", "```"]:
        if marker in text:
            start = text.index(marker) + len(marker)
            end = text.index("```", start)
            text = text[start:end].strip()
            break

    # 尝试找 { ... } 包围的 JSON
    if not text.startswith("{"):
        # 尝试找到第一个 { 和最后一个 }
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1]

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        print(f"[警告] JSON 解析失败: {e}")
        # 打印部分内容帮助调试
        print(f"  原始输出前500字符: {text[:500]}")
        return None


def main():
    import json
    import fitz

    pdf_path = "/Users/sky/Documents/文稿 - mac的MacBook Pro/02_工作/智谱IPP/AI_领域双周研究汇报.pdf"

    print("╔══════════════════════════════════════════════════════════╗")
    print("║  AI 领域双周研究汇报 PDF — Kimi API 结构识别测试        ║")
    print("╚══════════════════════════════════════════════════════════╝")

    # ── 1. PDF 提取 ──────────────────────────────────────────────
    print("\n[1] 提取 PDF...")
    doc = fitz.open(pdf_path)
    page_width = doc[0].rect.width
    page_count = len(doc)
    doc.close()

    raw_blocks = extract_pdf_blocks(pdf_path)
    blocks = build_blocks_with_visual_features(raw_blocks, page_width)
    blocks.sort(key=lambda b: (getattr(b, "_page", 0), getattr(b, "_y0", 0)))

    print(f"    页数: {page_count}, 总文本块: {len(blocks)}")
    print_summary(blocks)

    # ── 2. 构建 Prompt ────────────────────────────────────────────
    print("\n\n[2] 构建 Prompt...")
    from kimi_fabao.prompts import serialize_blocks, build_section_prompt

    serialized = serialize_blocks(blocks)
    system, user = build_section_prompt(
        serialized,
        window_idx=1,
        total_windows=1,
        has_revisions=False,
        few_shot=True,
    )

    print(f"    System prompt: {len(system)} chars")
    print(f"    User prompt: {len(user)} chars")

    # ── 3. 调用 Kimi ─────────────────────────────────────────────
    print("\n[3] 调用 Kimi API...")
    raw_output = call_kimi(system, user)

    # ── 4. 解析结果 ──────────────────────────────────────────────
    print("\n[4] 解析结果...")
    result = extract_json(raw_output)

    if result:
        sections = result.get("sections", [])
        print(f"\n识别到 {len(sections)} 个 section：\n")

        # 按层级打印结构树
        for s in sections:
            indent = "  " * (s.get("level", 1) - 1)
            heading = s.get("heading", "")[:60]
            role = s.get("role", "")
            conf = s.get("confidence", 0)
            tags = s.get("risk_tags", []) or []
            notes = s.get("notes", "")[:40] if s.get("notes") else ""

            tags_str = f" ⚑{','.join(tags)}" if tags else ""
            notes_str = f" [{notes}...]" if notes else ""
            print(f"  {indent}level={s.get('level','?')} {role:<12} {heading:<40} conf={conf:.2f}{tags_str}{notes_str}")

        # 打印完整 JSON
        print("\n\n── 完整 JSON 输出 ─────────────────────────────────────")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("\n⚠ JSON 解析失败，以下是原始输出：")
        print(raw_output[:3000])

    # ── 5. 与预期对比 ─────────────────────────────────────────────
    print("\n\n[5] 验证要点：")
    print("  • 层级是否与 PDF 中章节编号一致（一、二、三...）")
    print("  • 标题提取是否正确（章节名、项目名）")
    print("  • 风险标签是否有意义（非合同文档可适当简化）")
    print("  • notes 是否包含有用的观察（如编号异常、拆分块合并）")
    print("  • 置信度是否合理（0.9+ 对于结构化标题，0.8-0.9 对于正文切分）")


if __name__ == "__main__":
    main()
