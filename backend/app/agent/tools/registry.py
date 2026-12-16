"""工具注册表 + 统一执行器。

所有工具都经过同一层包装，获得：
- 参数白名单过滤（模型编造参数也不会炸）
- 超时控制
- 可重试异常自动重试一次
- 结构化错误 + 给用户的补救建议
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.agent.tools.base import ToolContext, ToolError, ToolResult
from app.utils.logx import brief

logger = logging.getLogger(__name__)

ToolFunc = Callable[..., Awaitable[ToolResult]]


@dataclass
class ToolSpec:
    name: str
    description: str
    args: dict[str, str]
    func: ToolFunc


TOOLS: dict[str, ToolSpec] = {}


def register(name: str, description: str, args: dict[str, str]):
    def decorator(func: ToolFunc) -> ToolFunc:
        TOOLS[name] = ToolSpec(name=name, description=description, args=args, func=func)
        return func

    return decorator


def catalog_text() -> str:
    lines: list[str] = []
    for spec in TOOLS.values():
        args = "，".join(f"{key}: {desc}" for key, desc in spec.args.items()) or "无参数"
        lines.append(f"- {spec.name}（{args}）：{spec.description}")
    return "\n".join(lines)


def _is_transient(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    if isinstance(exc, (ConnectionError, TimeoutError, asyncio.TimeoutError)):
        return True
    transient_keywords = ("timeout", "connection", "temporar", "unavailable", "reset")
    return any(keyword in name for keyword in transient_keywords) or any(
        keyword in str(exc).lower() for keyword in ("timeout", "connection reset", "temporarily")
    )


def _summarize(tool: str, data: dict[str, Any]) -> str:
    summary = data.get("summary")
    if isinstance(summary, str) and summary.strip():
        return summary.strip()
    defaults = {
        "knowledge_search": "知识库检索完成",
        "quiz_generate": "题目已生成",
        "study_plan_create": "学习计划已生成",
        "progress_report": "学习进度已汇总",
        "mistake_book": "错题本已更新",
        "calculator": "计算完成",
    }
    return defaults.get(tool, "执行完成")


async def run_tool(
    name: str,
    args: dict[str, Any] | None,
    ctx: ToolContext,
    timeout: int = 60,
) -> dict[str, Any]:
    started = time.perf_counter()
    spec = TOOLS.get(name)
    if spec is None:
        logger.error("【工具】未知工具：%s（可用：%s）", name, ", ".join(TOOLS))
        return {
            "ok": False,
            "tool": name,
            "data": {},
            "summary": "未找到工具",
            "error": f"未知工具：{name}",
            "hint": "请检查工具名是否正确",
            "latency_ms": 0,
        }

    if isinstance(args, str):
        args = {"query": args}
    raw_args = args if isinstance(args, dict) else {}

    # 只保留函数真正接受的参数，避免模型幻觉参数导致 TypeError
    signature = inspect.signature(spec.func)
    allowed = {
        param.name
        for param in signature.parameters.values()
        if param.name != "ctx" and param.kind in {param.POSITIONAL_OR_KEYWORD, param.KEYWORD_ONLY}
    }
    kwargs = {key: value for key, value in raw_args.items() if key in allowed}
    dropped = sorted(set(raw_args) - set(kwargs))
    if dropped:
        logger.info("【工具】%s 忽略未知参数：%s", name, ", ".join(dropped))
    logger.info("【工具】%s 开始 args=%s", name, brief(kwargs))

    last_error = ""
    last_hint = ""
    for attempt in range(2):
        try:
            result = await asyncio.wait_for(spec.func(ctx, **kwargs), timeout=timeout)
            latency = int((time.perf_counter() - started) * 1000)
            summary = _summarize(name, result.data or {})
            if result.ok:
                logger.info(
                    "【工具】%s 成功 %dms（第 %d 次尝试）：%s",
                    name,
                    latency,
                    attempt + 1,
                    summary,
                )
            else:
                logger.warning(
                    "【工具】%s 返回失败结果 %dms（第 %d 次尝试）：%s | %s",
                    name,
                    latency,
                    attempt + 1,
                    result.error or "未说明原因",
                    result.hint or "-",
                )
            return {
                "ok": bool(result.ok),
                "tool": name,
                "data": result.data or {},
                "summary": summary,
                "error": result.error,
                "hint": result.hint,
                "latency_ms": latency,
                "attempts": attempt + 1,
            }
        except ToolError as exc:
            last_error, last_hint = exc.message, exc.hint
            logger.warning(
                "【工具】%s 业务失败（第 %d 次尝试）：%s | hint=%s | retryable=%s",
                name,
                attempt + 1,
                exc.message,
                exc.hint or "-",
                exc.retryable,
            )
            if exc.retryable and attempt == 0:
                logger.warning("【工具】%s 0.6s 后重试", name)
                await asyncio.sleep(0.6)
                continue
            break
        except asyncio.TimeoutError:
            last_error = f"工具执行超时（>{timeout}s）"
            last_hint = "已尝试重试，可换一种更简单的请求或稍后再试"
            logger.warning("【工具】%s 超时（>%ss，第 %d 次尝试）", name, timeout, attempt + 1)
            if attempt == 0:
                logger.warning("【工具】%s 超时后重试一次", name)
                continue
            break
        except Exception as exc:  # noqa: BLE001
            last_error = f"工具执行异常：{str(exc)[:200]}"
            last_hint = "已捕获异常，可换一种方式重试；若持续失败请告知用户"
            logger.exception("【工具】%s 未捕获异常（第 %d 次尝试）", name, attempt + 1)
            if attempt == 0 and _is_transient(exc):
                logger.warning("【工具】%s 判定为瞬时故障，0.6s 后重试", name)
                await asyncio.sleep(0.6)
                continue
            break

    latency = int((time.perf_counter() - started) * 1000)
    logger.error("【工具】%s 最终失败 %dms：%s | hint=%s", name, latency, last_error, last_hint or "-")
    return {
        "ok": False,
        "tool": name,
        "data": {},
        "summary": "执行失败",
        "error": last_error,
        "hint": last_hint,
        "latency_ms": latency,
        "attempts": 2,
    }
