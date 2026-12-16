from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """LangGraph 的全局状态。

    这里刻意不放 checkpointer：短期记忆由 messages 表 + 摘要负责，
    这样刷新页面、换设备都能续上，也便于在数据库里直接审计。
    """

    user_id: int
    conversation_id: int
    query: str
    memory: Any            # MemoryBundle
    plan: dict[str, Any]
    step_results: list[dict[str, Any]]
    replans: int
    warnings: list[str]
    citations: list[dict[str, Any]]
    answer: str
    should_continue: bool
    db: Any                # AsyncSession（不参与序列化）
    emitter: Any           # Emitter（不参与序列化）
