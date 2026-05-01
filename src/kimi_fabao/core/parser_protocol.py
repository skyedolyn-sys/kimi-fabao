"""解析器抽象接口 — 所有文档格式解析器必须实现此协议."""

from abc import ABC, abstractmethod
from pathlib import Path

from kimi_fabao.core.models import Document


class ParserProtocol(ABC):
    """解析器必须实现的接口（Role Interface 模式）."""

    @abstractmethod
    def parse(self, file_path: str | Path) -> Document:
        """将文件解析为 Document 对象（含 Block 列表）."""

    @abstractmethod
    def supported_extensions(self) -> tuple[str, ...]:
        """返回本解析器支持的文件扩展名（含点），如 (".pdf", ".PDF")."""

    @property
    @abstractmethod
    def name(self) -> str:
        """解析器名称，用于日志和调试."""