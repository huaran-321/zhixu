"""日志辅助：把任意结构压缩成一行，便于在控制台观察 Agent 的执行过程。"""

from __future__ import annotations

import json
from typing import Any


def brief(value: Any, limit: int = 320) -> str:
    """序列化成单行文本；超长则截断，避免一条日志刷满屏幕。"""
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        text = str(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"
