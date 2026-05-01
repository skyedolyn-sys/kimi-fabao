"""文本处理工具函数."""

from __future__ import annotations

import re
import unicodedata


def clean_text(text: str) -> str:
    """清理文本：去除多余空白、不可见字符."""
    if not text:
        return ""

    # 规范化 Unicode（将全角转半角等）
    text = unicodedata.normalize("NFKC", text)
    # 折叠连续空白为单个空格
    text = re.sub(r"[ \t\xa0]+", " ", text)
    # 去掉首尾空白
    text = text.strip()
    # 去掉只含空白和标点的行
    if not re.search(r"\S", text):
        return ""
    return text


def sanitize_id(name: str) -> str:
    """将任意字符串规范化为安全的 ID（如用于 JSON key 或文件名）."""
    # 先 Unicode 规范化
    name = unicodedata.normalize("NFKC", name)
    # 替换非字母数字为下划线
    name = re.sub(r"[^a-zA-Z0-9_\-]", "_", name)
    # 去除连续下划线
    name = re.sub(r"_+", "_", name)
    # 限制长度
    if len(name) > 64:
        name = name[:64]
    return name.strip("_")


def truncate(text: str, max_len: int = 200, suffix: str = "...") -> str:
    """截断文本到最大长度."""
    if len(text) <= max_len:
        return text
    return text[: max_len - len(suffix)] + suffix


def remove_number_prefix(text: str) -> str:
    """去除文本开头的编号前缀，保留标题本身.

    示例：
    "第一章 总则" → "总则"
    "第一条 定义与解释" → "定义与解释"
    "（一）参与方" → "参与方"
    """
    patterns = [
        r"^第[一二三四五六七八九十百千\d]+[章节条款项节部]\s*",
        r"^[一二三四五六七八九十]+[、\s]+",
        r"^\d+[\.、\s]+",
        r"^[A-Z][\.、\s]+",
        r"^（[一二三四五六七八九十]+）\s*",
        r"^\([a-zA-Z\d]+\)\s*",
    ]
    for pattern in patterns:
        text = re.sub(pattern, "", text)
    return text.strip()


def is_likely_heading(text: str, max_words: int = 20) -> bool:
    """判断文本是否可能是标题（简短、无句尾标点或以冒号结尾）."""
    text = text.strip()
    if not text:
        return False
    if len(text.split()) > max_words:
        return False
    # 标题通常不以句号结尾
    if text.endswith(("。", "！", "？")):
        return False
    return True