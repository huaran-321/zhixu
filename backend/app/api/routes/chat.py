"""对话接口：POST /chat/stream（SSE 流式返回规划、工具执行、回答）。"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.services.agent_runner import Emitter, run_agent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["对话"])

_tasks: set[asyncio.Task] = set()


def _sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    content = (payload.content or "").strip()
    if not content:
        raise HTTPException(status_code=422, detail="消息不能为空")

    if payload.conversation_id:
        conversation = await db.get(Conversation, payload.conversation_id)
        if conversation is None or conversation.user_id != user.id:
            raise HTTPException(status_code=404, detail="会话不存在")
    else:
        conversation = Conversation(
            user_id=user.id,
            title=content.replace("\n", " ")[:24] or "新的对话",
            message_count=0,
        )
        db.add(conversation)
        await db.flush()

    user_message = Message(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=content,
        meta={},
    )
    db.add(user_message)
    conversation.message_count = (conversation.message_count or 0) + 1
    await db.commit()
    await db.refresh(user_message)

    conversation_id = conversation.id
    user_message_id = user_message.id
    emitter = Emitter()

    async def worker() -> None:
        try:
            await run_agent(user.id, conversation_id, content, emitter, user_message_id)
        except Exception:  # noqa: BLE001
            logger.exception("对话处理失败 conversation_id=%s", conversation_id)
            await emitter.emit("error", {"message": "服务处理失败，请稍后重试。你的问题已保存。"})
        finally:
            await emitter.close()

    task = asyncio.create_task(worker())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)

    async def event_stream():
        yield _sse(
            "meta",
            {"conversation_id": conversation_id, "user_message_id": user_message_id},
        )
        while True:
            try:
                item = await asyncio.wait_for(emitter.queue.get(), timeout=15)
            except asyncio.TimeoutError:
                # 心跳，避免网关/浏览器把长任务判定为超时
                yield ": ping\n\n"
                continue
            if item is None:
                break
            yield _sse(item.event, item.data)
            if item.event == "error":
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
