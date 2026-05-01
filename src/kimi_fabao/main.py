"""CLI 入口 — 一行命令完成文档结构化提取."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from kimi_fabao.parsers import UnifiedParser
from kimi_fabao.extractors import LLMExtractor, HybridExtractor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kimi_fabao")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="kimi-fabao — 文档结构化提取工具（支持 PDF / Word 含修订痕迹）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("input", type=Path, help="输入文件路径（PDF/DOCX）")
    parser.add_argument(
        "-o", "--output", type=Path, help="输出 JSON 路径（默认打印到 stdout）"
    )
    parser.add_argument(
        "-e", "--extractor",
        choices=["llm", "hybrid"],
        default="llm",
        help="提取器策略（默认 llm）",
    )
    parser.add_argument("--debug", action="store_true", help="启用调试日志")
    parser.add_argument(
        "--model",
        default=None,
        help="指定 LLM 模型（如 claude-sonnet-4-20250514）",
    )

    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # 检查文件存在
    if not args.input.exists():
        logger.error(f"文件不存在: {args.input}")
        return 1

    try:
        # 阶段1：解析
        logger.info(f"解析文件: {args.input}")
        unified_parser = UnifiedParser()
        document = unified_parser.parse(args.input)
        logger.info(f"解析完成，共 {document.block_count} 个文本块")

        # 阶段2：提取
        logger.info(f"使用提取器: {args.extractor}")
        if args.extractor == "llm":
            from kimi_fabao.extractors.llm_extractor import LLMConfig
            config = LLMConfig.from_env()
            if args.model:
                config.model = args.model
            extractor = LLMExtractor(config)
        else:
            extractor = HybridExtractor()

        sections = extractor.extract(document)

        # 阶段3：输出
        result = {
            "document_id": document.id,
            "source_path": str(document.source_path),
            "source_type": document.source_type,
            "blocks_count": document.block_count,
            "sections": [s.build_tree() for s in sections],
            "stats": document.build_tree()["stats"],
        }

        output = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            args.output.write_text(output, encoding="utf-8")
            logger.info(f"结果已写入: {args.output}")
        else:
            print(output)

        return 0

    except Exception as e:
        logger.exception(f"处理失败: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())