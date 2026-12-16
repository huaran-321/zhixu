"""记忆系统：短期会话记忆 + 长期持久化记忆。

短期：最近 N 条消息 + 会话摘要（超过阈值由模型压缩），随请求注入规划器。
长期：
  1. 结构化画像 —— user_profiles（水平、偏好、长期小结）；
  2. 语义记忆 —— 摘要与关键事实写入 Qdrant 的 memories collection，
     每次对话前按语义相关度召回，实现"跨会话记得你"。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.conversation import Conversation, Message
from app.models.user import UserProfile
from app.services.embeddings import embedding_service
from app.services.llm import generate_json, generate_text
from app.services.vector_store import vector_store
from app.utils.jsonx import as_str

logger = logging.getLogger(__name__)

MEMORY_EXTRACT_SYSTEM = """你是一个学习画像分析器。阅读用户与学习助理的对话，提取值得长期记住的信息。

只输出 JSON：
{
  "level": "入门|基础|进阶|熟练|未评估",
  "summary": "不超过80字的学习画像概述，包含目标、当前进度、明显短板",
  "facts": ["稳定的个人事实或偏好，如'正在准备考研数学一'，最多5条"],
  "preferences": ["学习方式偏好，如'喜欢先看例题再看概念'，最多3条"]
}

要求：
- 只记录用户明确表达过的信息，不要推测；
- 与学习无关的临时闲聊不要记录；
- 没有新信息时 facts / preferences 返回空数组。"""

CONVERSATION_SUMMARY_SYSTEM = """把下面的学习对话压缩成不超过 200 字的摘要，保留：
用户的学习目标、已确认的结论、尚未解决的问题。
直接输出摘要正文，不要任何前缀。"""


@dataclass
class MemoryBundle:
    profile_summary: str = ""
    level: str = "未评估"
    facts: list[str] = field(default_factory=list)
    preferences: list[str] = field(default_factory=list)
    conversation_summary: str = ""
    history: list[dict[str, str]] = field(default_factory=list)
    recalled: list[str] = field(default_factory=list)

    def to_prompt(self) -> str:
        parts: list[str] = []
        if self.profile_summary:
            parts.append(f"学习画像：{self.profile_summary}")
        if self.level and self.level != "未评估":
            parts.append(f"自评水平：{self.level}")
        if self.facts:
            parts.append("长期事实：" + "；".join(self.facts))
        if self.preferences:
            parts.append("学习偏好：" + "；".join(self.preferences))
        if self.recalled:
            parts.append("相关历史记忆：" + "；".join(self.recalled))
        if self.conversation_summary:
            parts.append(f"本会话早期摘要：{self.conversation_summary}")
        return "\n".join(parts) or "（暂无长期记忆，这是与用户的早期对话）"

    def to_history_messages(self):
        messages = []
        for item in self.history:
            if item["role"] == "user":
                messages.append(HumanMessage(content=item["content"]))
            elif item["role"] == "assistant":
                messages.append(AIMessage(content=item["content"]))
        return messages


async def get_or_create_profile(db: AsyncSession, user_id: int) -> UserProfile:
    profile = await db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if profile is None:
        profile = UserProfile(user_id=user_id, preferences={})
        db.add(profile)
        await db.flush()
    return profile


async def build_context(
    db: AsyncSession,
    user_id: int,
    conversation_id: int | None,
    query: str,
) -> MemoryBundle:
    bundle = MemoryBundle()
    profile = await get_or_create_profile(db, user_id)
    bundle.profile_summary = profile.long_term_summary
    bundle.level = profile.level
    prefs = profile.preferences or {}
    bundle.facts = [str(x) for x in (prefs.get("facts") or [])][:6]
    bundle.preferences = [str(x) for x in (prefs.get("preferences") or [])][:4]

    if conversation_id:
        conversation = await db.get(Conversation, conversation_id)
        if conversation:
            bundle.conversation_summary = conversation.summary
        rows = (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.id.desc())
                .limit(settings.short_term_message_limit)
            )
        ).scalars().all()
        bundle.history = [
            {"role": m.role, "content": m.content}
            for m in reversed(rows)
            if m.role in {"user", "assistant"} and m.content
        ]
        # 当前这轮的用户消息由调用方单独传入，避免在提示词里出现两次
        if bundle.history and bundle.history[-1]["role"] == "user" and bundle.history[-1]["content"] == query:
            bundle.history.pop()

    try:
        count = await vector_store.count(settings.qdrant_memory_collection, user_id)
        if count > 0:
            vector = await embedding_service.embed_query(query[:500])
            hits = await vector_store.search(
                settings.qdrant_memory_collection,
                vector,
                user_id=user_id,
                limit=settings.memory_recall_top_k,
            )
            bundle.recalled = [
                str(hit["payload"].get("text", ""))[:160]
                for hit in hits
                if float(hit["score"]) > 0.35
            ]
    except Exception as exc:  # noqa: BLE001
        logger.warning("长期记忆召回失败（不影响本轮回答）：%s", exc)

    return bundle


async def remember_turn(
    user_id: int,
    conversation_id: int,
    user_text: str,
    assistant_text: str,
) -> None:
    """每轮结束后异步执行；任何异常只记日志，绝不影响用户请求。"""
    try:
        async with AsyncSessionLocal() as db:
            profile = await get_or_create_profile(db, user_id)
            profile.turn_count += 1
            await db.flush()

            if profile.turn_count % 3 == 0:
                await _extract_profile(db, profile, user_text, assistant_text)

            conversation = await db.get(Conversation, conversation_id)
            if conversation and conversation.message_count >= 6 and conversation.message_count % 8 == 0:
                await _refresh_summary(db, conversation)

            await db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("长期记忆写入失败（已忽略）")


async def _extract_profile(
    db: AsyncSession, profile: UserProfile, user_text: str, assistant_text: str
) -> None:
    transcript = f"用户：{user_text[:1200]}\n助理：{assistant_text[:1600]}"
    data = await generate_json(MEMORY_EXTRACT_SYSTEM, transcript, temperature=0.0, retries=1)
    if not isinstance(data, dict):
        return

    facts = [as_str(x) for x in (data.get("facts") or []) if as_str(x)][:5]
    preferences = [as_str(x) for x in (data.get("preferences") or []) if as_str(x)][:3]
    summary = as_str(data.get("summary"))
    level = as_str(data.get("level"))
    if level:
        profile.level = level

    old = dict(profile.preferences or {})
    old_facts = [str(x) for x in (old.get("facts") or [])]
    old_prefs = [str(x) for x in (old.get("preferences") or [])]
    merged_facts = list(dict.fromkeys(old_facts + facts))[-12:]
    merged_prefs = list(dict.fromkeys(old_prefs + preferences))[-8:]
    old["facts"] = merged_facts
    old["preferences"] = merged_prefs
    old["updated_at"] = datetime.now().isoformat(timespec="seconds")
    profile.preferences = old

    if summary:
        profile.long_term_summary = (
            f"{profile.long_term_summary}；{summary}" if profile.long_term_summary else summary
        )[:1200]

    memory_texts = facts + preferences
    if summary:
        memory_texts.insert(0, summary)
    if memory_texts:
        await _save_memories(db, profile.user_id, memory_texts, kind="profile")


async def _refresh_summary(db: AsyncSession, conversation: Conversation) -> None:
    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.id.desc())
            .limit(12)
        )
    ).scalars().all()
    if not rows:
        return
    transcript = "\n".join(
        f"{'用户' if m.role == 'user' else '助理'}：{m.content[:800]}" for m in reversed(rows)
    )
    summary = await generate_text(
        CONVERSATION_SUMMARY_SYSTEM, transcript, temperature=0.2
    )
    if summary:
        conversation.summary = summary[:800]


async def _save_memories(
    db: AsyncSession, user_id: int, texts: list[str], kind: str
) -> None:
    vectors = await embedding_service.embed_documents(texts)
    payloads = [
        {
            "user_id": user_id,
            "text": text,
            "kind": kind,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        for text in texts
    ]
    await vector_store.upsert(settings.qdrant_memory_collection, vectors, payloads)
