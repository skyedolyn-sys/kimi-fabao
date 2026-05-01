#!/usr/bin/env python3
"""
供应商尽调报告 PDF — 结构识别测试脚本
使用 PyMuPDF (fitz) 提取 PDF 文本+位置，构建 Block 列表后测试 Prompt。

用法：
    PYTHONPATH=src python3 scripts/test_pdf_structure.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def extract_pdf_blocks(pdf_path: str):
    """
    使用 PyMuPDF 提取 PDF 文本块，包含位置、字体信息。
    返回 Block 列表（与 kimi_fabao.core.models.Block 兼容的字典列表）。
    """
    import fitz

    doc = fitz.open(pdf_path)
    blocks = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        # 获取带字体信息的文本
        # flags: 1=incomplete, 2=block, 4=eol, 8=eow, 16=newline
        mat = fitz.Matrix(1, 1)  # 基础缩放
        clip = fitz.Rect(0, 0, page.rect.width, page.rect.height)

        # 获取字典形式文本（包含字体信息）
        raw_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

        for block in raw_dict["blocks"]:
            if block["type"] != 0:  # 0 = text block
                continue

            for line in block["lines"]:
                for span in line["spans"]:
                    text = span["text"].strip()
                    if not text:
                        continue

                    # 从 PyMuPDF 的字体信息推断视觉特征
                    font_name = span.get("font", "")
                    font_size = span.get("size", 10.5)
                    bbox = span["bbox"]
                    x0 = bbox[0]
                    # 左缩进近似：第一个字符的 x 位置相对于文本区域的偏移
                    # 对于正文，x0 通常是正文边距附近

                    # 判断加粗/斜体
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
                        # indentation 由调用方计算
                        "visual": None,  # 稍后填充
                    })

    doc.close()
    return blocks


def build_blocks_with_visual_features(pdf_blocks: list, page_width: float = 595.0):
    """
    根据 PDF 坐标计算缩进，填充 VisualFeatures。
    同时做启发式标题识别（基于字号+加粗+位置）。
    """
    from kimi_fabao.core.models import Block, VisualFeatures, RevisionInfo

    if not pdf_blocks:
        return []

    # 计算全局字号统计，识别标题字号
    all_sizes = [b["font_size"] for b in pdf_blocks]
    max_size = max(all_sizes)

    # 正文字号众数
    from collections import Counter
    size_counts = Counter(all_sizes)
    common_size = size_counts.most_common(1)[0][0]

    # 收集正文基准 x0：
    # 策略：跳过单独的 ● 符号块（bullet），找第一个含实质文字的 x0
    # 因为某些 PDF 把 ● 单独放在一行，导致其 x0 被误判为正文边距
    non_bullet_blocks = [b for b in pdf_blocks if b["text"].strip() not in ("●", "•", "○", "·", "∗", "*", "–", "—", "－")]
    if non_bullet_blocks:
        base_x0 = min(b["x0"] for b in non_bullet_blocks)
    else:
        base_x0 = 72.0

    result = []

    for b in pdf_blocks:
        # 计算缩进（相对于正文基准）
        indent_pts = max(0.0, b["x0"] - base_x0)
        # 归一化为近似pt
        indent_pts = round(indent_pts, 1)

        # 判断是否是标题
        # 策略：字号大于正文+1.5 或 加粗
        is_title = b["is_bold"] or b["font_size"] >= common_size + 1.5

        visual = VisualFeatures(
            font_size=b["font_size"],
            is_bold=b["is_bold"],
            is_italic=b["is_italic"],
            indentation=indent_pts,
            source_index=b.get("source_index", 0),
        )

        block = Block(
            id=b["id"],
            text=b["text"],
            raw_text=b["raw_text"],
            deleted_text="",
            visual=visual,
            revision=RevisionInfo(),
            # 附加元数据（不影响核心模型）
            _page=b["page"],
            _y0=b["y0"],
        )
        result.append(block)

    return result


def print_structure_tree(blocks: list):
    """按 PDF 页面和 Y 坐标顺序打印结构树，便于人工验证。"""
    print("\n── PDF 原始文本块 ─────────────────────────────────────")
    for b in blocks:
        font_size = b.visual.font_size if b.visual else "?"
        is_bold = "★" if (b.visual and b.visual.is_bold) else " "
        indent = b.visual.indentation if b.visual else 0
        indent_str = f"{'  ' * max(0, int(indent / 20))}"
        page_info = f"[p{b._page}]" if hasattr(b, "_page") else ""
        # 截断太长
        text = b.text[:80] + ("..." if len(b.text) > 80 else "")
        print(f"{is_bold}({font_size}pt) {indent_str}{page_info} {text}")


def run_llm_extraction(blocks: list) -> dict | None:
    """调用 LLM 进行结构识别（需要 API key）。"""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("\n[跳过] 未设置 ANTHROPIC_API_KEY")
        return None

    try:
        from anthropic import Anthropic
    except ImportError:
        print("[跳过] 请安装: pip install anthropic")
        return None

    from kimi_fabao.prompts import serialize_blocks, build_section_prompt

    client = Anthropic(api_key=api_key)
    serialized = serialize_blocks(blocks)
    system, user = build_section_prompt(
        serialized,
        window_idx=1,
        total_windows=1,
        has_revisions=False,
        few_shot=True,
    )

    print("\n正在调用 LLM...")
    import json
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    raw_text = response.content[0].text

    # 提取 JSON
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

    return json.loads(json_str)


def main():
    import fitz
    import json

    pdf_path = '/Users/sky/Documents/文稿 - mac的MacBook Pro/02_工作/算力相关/供应商初步尽调报告.pdf'

    print("╔══════════════════════════════════════════════════════════╗")
    print("║   供应商尽调报告 PDF — 结构识别测试                      ║")
    print("╚══════════════════════════════════════════════════════════╝")

    # ── 1. 提取 PDF ─────────────────────────────────────────────
    print("\n[1] 提取 PDF 文本块...")
    doc = fitz.open(pdf_path)
    page_width = doc[0].rect.width
    page_count = len(doc)
    doc.close()

    raw_blocks = extract_pdf_blocks(pdf_path)
    print(f"    总文本块数: {len(raw_blocks)}, 页数: {page_count}")

    # ── 2. 构建 VisualFeatures ───────────────────────────────────
    print("\n[2] 计算视觉特征（字号、缩进）...")
    blocks = build_blocks_with_visual_features(raw_blocks, page_width)

    # 按页面+Y排序
    blocks.sort(key=lambda b: (getattr(b, "_page", 0), getattr(b, "_y0", 0)))
    # source_index 在 build_blocks_with_visual_features 中通过 VisualFeatures 记录了
    # 无需在此处重复设置

    # 打印结构树
    print_structure_tree(blocks)

    # ── 3. 块序列化预览 ─────────────────────────────────────────
    print("\n\n[3] 序列化预览（前 20 块）...")
    from kimi_fabao.prompts import serialize_blocks

    serialized_all = serialize_blocks(blocks)
    for line in serialized_all.split('\n')[:20]:
        print(line)

    # ── 4. 预期结构（人工预设）───────────────────────────────────
    print("\n\n[4] 预期结构（人工对照 PDF 预设）")
    expected = {
        "sections": [
            {"index": 0, "level": 1, "role": "title", "heading": "算力资源供应商 · 初步尽调结果填报", "heading_clean": "算力资源供应商 · 初步尽调结果填报", "content": "（基于江南大数据产业园及相关宣介材料整理）", "confidence": 0.98, "risk_tags": [], "notes": ""},
            {"index": 1, "level": 2, "role": "chapter", "heading": "一、现有算力中心 · 基础设施与规模", "heading_clean": "现有算力中心", "content": "", "confidence": 0.98, "risk_tags": [], "notes": ""},
            {"index": 2, "level": 3, "role": "section", "heading": "1.1 数据中心概况", "heading_clean": "数据中心概况", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            # 子项：数据中心概况正文 ● 地理分布与规模、● 电力容量、● 网络带宽、● 制冷与PUE、● 合规认证
            {"index": 3, "level": 3, "role": "section", "heading": "1.2 GPU/加速卡设备清单", "heading_clean": "GPU/加速卡设备清单", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            {"index": 4, "level": 3, "role": "section", "heading": "1.3 存储与网络", "heading_clean": "存储与网络", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            {"index": 5, "level": 2, "role": "chapter", "heading": "二、可调用算力 · 短期资源保障", "heading_clean": "可调用算力", "content": "", "confidence": 0.98, "risk_tags": [], "notes": ""},
            {"index": 6, "level": 3, "role": "section", "heading": "2.1 当前利用率与可用余量", "heading_clean": "当前利用率与可用余量", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            {"index": 7, "level": 3, "role": "section", "heading": "2.2 交付时间线", "heading_clean": "交付时间线", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            {"index": 8, "level": 3, "role": "section", "heading": "2.3 使用模式", "heading_clean": "使用模式", "content": "", "confidence": 0.95, "risk_tags": [], "notes": ""},
            {"index": 9, "level": 2, "role": "chapter", "heading": "三、商务与合作条件（补充建议）", "heading_clean": "商务与合作条件", "content": "", "confidence": 0.95, "risk_tags": [], "notes": "编号跳转为5.1/5.4，疑似原文编号不一致，需确认"},
            {"index": 10, "level": 3, "role": "section", "heading": "5.1 公司资质与信用", "heading_clean": "公司资质与信用", "content": "", "confidence": 0.90, "risk_tags": [], "notes": "编号5.1与章节三不一致，可能是原文排版问题"},
            {"index": 11, "level": 3, "role": "section", "heading": "5.4 技术支持与增值", "heading_clean": "技术支持与增值", "content": "", "confidence": 0.90, "risk_tags": [], "notes": "编号5.4而非3.x，疑似原文编号错误"},
            {"index": 12, "level": 2, "role": "chapter", "heading": "四、智谱侧可能追问的高优问题响应", "heading_clean": "智谱侧可能追问的高优问题响应", "content": "", "confidence": 0.98, "risk_tags": [], "notes": ""},
        ]
    }

    print(f"\n预期 {len(expected['sections'])} 个章节/节级 section")
    print("\n预期层级结构：")
    for s in expected["sections"]:
        indent = "  " * (s["level"] - 1)
        print(f"  {indent}level={s['level']} {s['role']}: {s['heading']}")
        if s["notes"]:
            print(f"  {indent}  notes: {s['notes']}")

    # ── 5. LLM 真实调用 ──────────────────────────────────────────
    print("\n\n[5] LLM 结构识别（设置 ANTHROPIC_API_KEY 后启用）...")
    llm_result = run_llm_extraction(blocks)

    if llm_result:
        print(f"\nLLM 识别结果：{len(llm_result.get('sections', []))} 个 section")
        print(json.dumps(llm_result, ensure_ascii=False, indent=2)[:4000])
    else:
        print("    跳过了 LLM 调用（需要 API key）")

    # ── 6. 关键发现总结 ─────────────────────────────────────────
    print("\n\n── 关键发现 ─────────────────────────────────────────────")
    print("1. 正文使用 ● 项目符号（如 ● 地理分布与规模），非标准条款编号")
    print("2. 章节编号：一、二、三、四，但子节用 1.1/2.2 等数字编号")
    print("3. 章节三（商务条件）编号异常：5.1/5.4 而非 3.x")
    print("   → LLM 应能识别编号顺序有误，并合理归类（可注明'编号存疑'）")
    print("4. 文件为尽调报告（非合同），层级结构较浅（最深2-3层）")
    print("5. 含多页表格型布局（● 项目列表），适合段落级切分")
    print("\n结论：此文档用 LLM 识别层级结构是合适的，结构较为规整。")


if __name__ == "__main__":
    main()