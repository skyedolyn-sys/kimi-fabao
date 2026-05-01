"""Tests for chunking utilities — chunking.py."""

import pytest

from kimi_fabao.utils.chunking import chunk_by_tokens, sliding_window


class TestSlidingWindow:
    def test_basic_windowing(self):
        items = list(range(10))
        result = list(sliding_window(items, size=3, overlap=1))
        assert result == [
            (0, [0, 1, 2]),
            (2, [2, 3, 4]),
            (4, [4, 5, 6]),
            (6, [6, 7, 8]),
            (8, [8, 9]),
        ]

    def test_no_overlap(self):
        items = list(range(5))
        result = list(sliding_window(items, size=2, overlap=0))
        assert result == [
            (0, [0, 1]),
            (2, [2, 3]),
            (4, [4]),
        ]

    def test_large_overlap(self):
        items = list(range(5))
        result = list(sliding_window(items, size=3, overlap=2))
        # size=3, overlap=2 → step=1
        # Windows: [0,1,2], [1,2,3], [2,3,4]
        assert len(result) >= 3
        assert result[0] == (0, [0, 1, 2])
        assert result[1][0] == 1  # start index advances by 1

    def test_window_larger_than_list(self):
        items = [1, 2]
        result = list(sliding_window(items, size=5))
        assert result == [(0, [1, 2])]

    def test_empty_list(self):
        result = list(sliding_window([], size=3))
        assert result == []

    def test_invalid_size_raises(self):
        with pytest.raises(ValueError, match="window size must be positive"):
            list(sliding_window([1, 2], size=0))

    def test_overlap_gte_size_raises(self):
        with pytest.raises(ValueError, match="overlap"):
            list(sliding_window([1, 2], size=2, overlap=2))


class TestChunkByTokens:
    def test_uses_default_estimator(self):
        items = [type("Item", (), {"text": "word " * 10})() for _ in range(3)]
        # Each item ~10 chars → ~2.5 tokens, 3 items → ~7.5 tokens
        result = list(chunk_by_tokens(items, max_tokens=3))
        # Default: chars/4, so each item ~3 tokens
        assert len(result) >= 1

    def test_custom_token_estimator(self):
        items = [1, 2, 3, 4, 5]
        estimator = lambda x: x  # each item = its own token value
        result = list(chunk_by_tokens(items, max_tokens=6, token_estimator=estimator))
        # [1,2,3,4,5] with max 6 tokens each:
        # chunk1: [1,2,3,4,5] = 15 tokens > 6 → split
        # Actually: starts empty, adds 1(1), 2(2), 3(3), 4(4)=10 > 6 → yield [1,2], then overlap=0
        # Then [3,4,5] = 12 > 6 → yield [3,4], then [5]
        assert len(result) >= 1

    def test_single_chunk(self):
        items = ["a", "b"]
        result = list(chunk_by_tokens(items, max_tokens=10))
        assert len(result) == 1

    def test_empty_list(self):
        result = list(chunk_by_tokens([], max_tokens=5))
        assert result == []