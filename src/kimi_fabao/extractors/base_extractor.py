"""提取器基类 — 提供通用工具方法（重试、日志、块过滤等）."""

from __future__ import annotations

import time
from abc import ABC

from kimi_fabao.core.models import Block, Document, Section
from kimi_fabao.core.extractor_protocol import ExtractorProtocol


class BaseExtractor(ExtractorProtocol, ABC):
    """所有提取器的公共基类，提供通用工具方法."""

    name = "base_extractor"
    description = "提取器基类"

    def extract(self, document: Document) -> list[Section]:
        raise NotImplementedError

    # ─── 通用工具 ───────────────────────────────────────────

    @staticmethod
    def filter_headings(blocks: list[Block]) -> list[Block]:
        """筛选出推断为标题的块（inferred_level is not None）."""
        return [b for b in blocks if b.inferred_level is not None]

    @staticmethod
    def filter_texts(blocks: list[Block]) -> list[Block]:
        """筛选出普通段落块（inferred_level is None）."""
        return [b for b in blocks if b.inferred_level is None]

    @staticmethod
    def group_by_page(blocks: list[Block]) -> dict[int, list[Block]]:
        """按页码分组，返回 {page_number: [blocks]}. page_number 为 None 时归入 -1."""
        groups: dict[int, list[Block]] = {}
        for block in blocks:
            pg = block.visual.page_number if block.visual.page_number is not None else -1
            groups.setdefault(pg, []).append(block)
        return dict(sorted(groups.items()))

    @staticmethod
    def retry_with_backoff(fn, max_retries: int = 3, initial_delay: float = 1.0):
        """简单指数退避重试装饰器（用于 LLM 调用）."""
        for attempt in range(max_retries):
            try:
                return fn()
            except Exception as e:
                if attempt == max_retries - 1:
                    raise
                delay = initial_delay * (2 ** attempt)
                time.sleep(delay)
                raise e from None