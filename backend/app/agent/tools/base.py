from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ToolResult:
    ok: bool = True
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    hint: str = ""

    def with_summary(self, summary: str) -> "ToolResult":
        self.data.setdefault("summary", summary)
        return self


class ToolError(Exception):
    """工具可预期的业务异常。hint 会展示给用户/修复节点。"""

    def __init__(self, message: str, hint: str = "", retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.retryable = retryable


@dataclass
class ToolContext:
    db: AsyncSession
    user_id: int
    conversation_id: int | None = None
    emitter: Any = None


async def emit_event(emitter: Any, event: str, data: dict[str, Any]) -> None:
    if emitter is None:
        return
    try:
        await emitter.emit(event, data)
    except Exception:  # noqa: BLE001
        # 前端断连不应影响 Agent 继续跑完
        pass
