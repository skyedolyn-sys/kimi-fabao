"""分块工具 — Sliding Window 实现，用于长文档处理."""

from __future__ import annotations

from typing import Callable, TypeVar, Iterator

T = TypeVar("T")


def sliding_window(
    items: list[T],
    size: int,
    overlap: int = 0,
    step: int | None = None,
) -> Iterator[tuple[int, list[T]]]:
    """滑动窗口生成器.

    Args:
        items: 要分块的列表
        size: 窗口大小（元素数量）
        overlap: 窗口间重叠元素数量
        step: 步长（默认 = size - overlap）

    Yields:
        (start_index, window_items) 元组

    Example:
        >>> list(sliding_window([1,2,3,4,5], size=3, overlap=1))
        [(0, [1,2,3]), (2, [3,4,5])]
    """
    if size <= 0:
        raise ValueError(f"window size must be positive, got {size}")
    if overlap < 0:
        raise ValueError(f"overlap must be non-negative, got {overlap}")
    if overlap >= size:
        raise ValueError(f"overlap ({overlap}) must be less than size ({size})")

    step = step if step is not None else (size - overlap)
    if step <= 0:
        raise ValueError(f"step must be positive, got {step}")

    start = 0
    idx = 0
    while start < len(items):
        window = items[start : start + size]
        yield start, window
        start += step
        idx += 1


def chunk_by_tokens(
    items: list[T],
    max_tokens: int,
    token_estimator: Callable[[T], int] | None = None,
    overlap: int = 0,
) -> Iterator[tuple[int, list[T]]]:
    """按 token 数量分块（智能版）.

    Args:
        items: 块列表
        max_tokens: 每个 chunk 最大 token 数（估算）
        token_estimator: 每个元素的 token 估算函数，默认用字符数/4
        overlap: chunk 间重叠的元素数

    Yields:
        (start_index, chunk_items) 元组
    """
    if token_estimator is None:
        token_estimator = lambda item: len(str(getattr(item, "text", str(item)))) // 4

    chunk: list[T] = []
    start_idx = 0
    current_tokens = 0

    for i, item in enumerate(items):
        item_tokens = token_estimator(item)
        if chunk and (current_tokens + item_tokens > max_tokens):
            yield start_idx, chunk
            # 重叠
            overlap_count = min(overlap, len(chunk) - 1)
            overlap_items = chunk[-overlap_count:] if overlap_count else []
            chunk = overlap_items + [item]
            start_idx = i - len(overlap_items)
            current_tokens = sum(token_estimator(x) for x in chunk)
        else:
            chunk.append(item)
            current_tokens += item_tokens

    if chunk:
        yield start_idx, chunk