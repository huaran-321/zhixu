"""统一的模型接入层。

分工：
- DeepSeek  : 规划 / 决策 / 作答 / 出题（主力）
- SiliconFlow: bge-m3 向量化；Qwen 作为主模型不可用时的兜底

任何一次调用失败都不会让上层崩溃，而是回退到备用模型或返回 None，
由 Agent 的修复节点决定下一步。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

from app.core.config import settings
from app.utils.jsonx import extract_json

logger = logging.getLogger(__name__)


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return ""


@lru_cache(maxsize=8)
def _primary(temperature: float) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=temperature,
        timeout=90,
        max_retries=1,
        streaming=True,
    )


@lru_cache(maxsize=4)
def _fallback(temperature: float) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.siliconflow_model,
        api_key=settings.siliconflow_api_key,
        base_url=settings.siliconflow_base_url,
        temperature=temperature,
        timeout=90,
        max_retries=1,
        streaming=True,
    )


@lru_cache(maxsize=4)
def _json_model(temperature: float = 0.0) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=temperature,
        timeout=90,
        max_retries=1,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


@lru_cache(maxsize=4)
def _json_fallback(temperature: float = 0.0) -> ChatOpenAI:
    """主模型的 JSON 模式不可用时，用硅基流动的 Qwen 兜底。"""
    return ChatOpenAI(
        model=settings.siliconflow_model,
        api_key=settings.siliconflow_api_key,
        base_url=settings.siliconflow_base_url,
        temperature=temperature,
        timeout=90,
        max_retries=1,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


async def generate_text(
    system: str,
    user: str,
    temperature: float = 0.4,
    history: list[BaseMessage] | None = None,
) -> str:
    """非流式生成，主模型失败自动切备用模型。"""
    from langchain_core.messages import HumanMessage, SystemMessage

    messages: list[BaseMessage] = [SystemMessage(content=system)]
    if history:
        messages.extend(history)
    messages.append(HumanMessage(content=user))

    for model in (_primary(temperature), _fallback(temperature)):
        try:
            result = await model.ainvoke(messages)
            return _content_to_text(result.content).strip()
        except Exception as exc:  # noqa: BLE001
            logger.warning("模型调用失败(%s)：%s", model.model_name, exc)
    return ""


async def stream_text(
    system: str,
    user: str,
    temperature: float = 0.5,
    history: list[BaseMessage] | None = None,
) -> AsyncIterator[str]:
    """流式生成。只有在「还没有吐出任何字符」时才允许切换备用模型。"""
    from langchain_core.messages import HumanMessage, SystemMessage

    messages: list[BaseMessage] = [SystemMessage(content=system)]
    if history:
        messages.extend(history)
    messages.append(HumanMessage(content=user))

    emitted = False
    for idx, model in enumerate((_primary(temperature), _fallback(temperature))):
        try:
            async for chunk in model.astream(messages):
                text = _content_to_text(chunk.content)
                if text:
                    emitted = True
                    yield text
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("流式调用失败(model=%s, fallback=%s)：%s", model.model_name, idx, exc)
            if emitted:
                raise


async def generate_json(
    system: str,
    user: str,
    temperature: float = 0.0,
    retries: int = 2,
) -> Any | None:
    """要求模型输出 JSON，并做多级解析容错。"""
    from langchain_core.messages import HumanMessage, SystemMessage

    messages = [SystemMessage(content=system), HumanMessage(content=user)]
    models = (_json_model(temperature), _json_fallback(temperature))
    for attempt in range(retries + 1):
        for model in models:
            try:
                result = await model.ainvoke(messages)
                text = _content_to_text(result.content)
                data = extract_json(text)
                if data is not None:
                    return data
                logger.warning(
                    "JSON 解析失败(model=%s, 第 %s 次)，原始输出前 200 字：%s",
                    model.model_name,
                    attempt + 1,
                    text[:200],
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "JSON 模式调用失败(model=%s, 第 %s 次)：%s",
                    model.model_name,
                    attempt + 1,
                    exc,
                )

        if attempt < retries:
            messages.append(
                HumanMessage(content="你的上一条输出不是合法 JSON。请只输出 JSON 本身，不要任何解释、不要代码块。")
            )
            await asyncio.sleep(0.4)
    return None
