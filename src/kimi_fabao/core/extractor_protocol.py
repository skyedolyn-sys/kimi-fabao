"""提取器抽象接口 — 结构化识别的核心策略入口."""

from abc import ABC, abstractmethod

from kimi_fabao.core.models import Document, Block


class ExtractorProtocol(ABC):
    """提取器必须实现的接口."""

    @abstractmethod
    def extract(self, document: Document) -> list[Section]:
        """从 Document.blocks 中识别层级结构，返回 Section 树列表."""

    @property
    @abstractmethod
    def name(self) -> str:
        """提取器名称."""

    @property
    @abstractmethod
    def description(self) -> str:
        """简短描述，供配置时参考."""