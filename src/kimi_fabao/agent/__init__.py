"""Agent 层 — 结构自检与修正模块."""

from kimi_fabao.agent.structure_agent import StructureAgent, ContextAwareAgent

__all__ = [
    "StructureAgent",       # 纯规则修正（Level 跳跃回溯、嵌套自检）
    "ContextAwareAgent",     # 上下文感知修正（需 LLM，适合高精度场景）
]