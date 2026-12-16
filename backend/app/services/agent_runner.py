"""Agent 运行器：把 LangGraph 的执行过程转成 SSE 事件，并负责落库。"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from app.agent.graph import agent_graph
from app.db.session import AsyncSessionLocal
from app.models.conversation import Conversation, Message
from app.models.study import AgentTrace
from app.services.memory import build_context, remember_turn

logger = logging.getLogger(__name__)

_background_tasks: set[asyncio.Task] = set()


@dataclass
class StreamEvent:
    event: str
    data: dict[str, Any]


class Emitter:
    """节点通过它把事件放进队列，路由层负责转成 SSE。"""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()

    async def emit(self, event: str, data: dict[str, Any] | None = None) -> None:
        await self.queue.put(StreamEvent(event, data or {}))

    async def close(self) -> None:
        await self.queue.put(None)


def _serialize_steps(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "step_id": item.get("step_id"),
            "title": item.get("title"),
            "tool": item.get("tool"),
            "args": item.get("args") or {},
            "status": item.get("status"),
            "summary": item.get("summary"),
            "error": item.get("error"),
            "hint": item.get("hint"),
            "latency_ms": item.get("latency_ms", 0),
            "attempts": item.get("attempts", 1),
            "preview": item.get("preview") or {},
        }
        for item in results
    ]


def _fallback_result(message: str) -> dict[str, Any]:
    return {
        "answer": (
            "## 处理未完成\n\n"
            f"{message}\n\n"
            "你的问题已经保存，可以直接重试；如果持续失败，请检查后端日志与模型密钥配置。"
        ),
        "plan": {},
        "step_results": [],
        "citations": [],
        "warnings": [message],
        "replans": 0,
    }


async def run_agent(
    user_id: int,
    conversation_id: int,
    query: str,
    emitter: Emitter,
    user_message_id: int | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    logger.info(
        "【轮次】开始 conversation=%s user=%s query=%s",
        conversation_id,
        user_id,
        query[:120].replace("\n", " "),
    )

    async with AsyncSessionLocal() as db:
        try:
            memory = await build_context(db, user_id, conversation_id, query)
        except Exception:  # noqa: BLE001
            logger.exception("加载记忆失败，使用空上下文继续")
            from app.services.memory import MemoryBundle

            memory = MemoryBundle()

        await emitter.emit(
            "memory",
            {
                "profile": memory.profile_summary,
                "level": memory.level,
                "facts": memory.facts,
                "recalled": memory.recalled,
            },
        )
        logger.info(
            "【记忆】水平=%s 事实=%d 召回=%d 历史消息=%d",
            memory.level or "-",
            len(memory.facts),
            len(memory.recalled),
            len(memory.history),
        )

        state = {
            "user_id": user_id,
            "conversation_id": conversation_id,
            "query": query,
            "memory": memory,
            "plan": {},
            "step_results": [],
            "replans": 0,
            "warnings": [],
            "citations": [],
            "answer": "",
            "db": db,
            "emitter": emitter,
        }

        try:
            result = await agent_graph.ainvoke(state, config={"recursion_limit": 30})
        except Exception as exc:  # noqa: BLE001
            logger.exception("Agent 图执行失败")
            result = _fallback_result(f"Agent 执行出现异常：{str(exc)[:180]}")

        answer = (result.get("answer") or "").strip()
        if not answer:
            answer = "抱歉，本轮没有生成有效回答，请重试或换一种问法。"
            await emitter.emit("token", {"delta": answer})

        latency_ms = int((time.perf_counter() - started) * 1000)
        steps = _serialize_steps(result.get("step_results") or [])
        warnings = result.get("warnings") or []
        plan = result.get("plan") or {}
        citations = result.get("citations") or []

        conversation = await db.get(Conversation, conversation_id)
        if conversation is not None:
            if not conversation.title or conversation.title == "新的对话":
                conversation.title = (query.strip().replace("\n", " ")[:24] or "新的对话")
            conversation.message_count = (conversation.message_count or 0) + 1

        meta = {
            "plan": plan,
            "steps": steps,
            "citations": citations,
            "warnings": warnings,
            "replans": result.get("replans", 0),
            "latency_ms": latency_ms,
        }
        message = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role="assistant",
            content=answer,
            meta=meta,
        )
        db.add(message)
        await db.flush()

        trace = AgentTrace(
            user_id=user_id,
            conversation_id=conversation_id,
            message_id=message.id,
            query=query,
            plan=plan,
            steps=steps,
            warnings=warnings,
            replans=int(result.get("replans", 0) or 0),
            latency_ms=latency_ms,
        )
        db.add(trace)
        await db.commit()

        await emitter.emit(
            "done",
            {
                "message_id": message.id,
                "user_message_id": user_message_id,
                "conversation_id": conversation_id,
                "trace_id": trace.id,
                "latency_ms": latency_ms,
                "steps": len(steps),
            },
        )

        # 长期记忆在后台异步沉淀，不阻塞用户
        task = asyncio.create_task(remember_turn(user_id, conversation_id, query, answer))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

        logger.info(
            "【轮次】结束 conversation=%s 步骤=%d 成功=%d 修复=%d 告警=%d 引用=%d 耗时=%dms",
            conversation_id,
            len(steps),
            sum(1 for item in steps if item.get("status") == "success"),
            int(result.get("replans", 0) or 0),
            len(warnings),
            len(citations),
            latency_ms,
        )
        return {"message_id": message.id, "trace_id": trace.id, "latency_ms": latency_ms}
