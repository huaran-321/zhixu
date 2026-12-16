"""LangGraph 的四个节点：规划 → 执行 → 自检修复 → 回答。

自主规划的体现：
  plan_node 先把任务拆成步骤并推给前端；
  execute_node 逐步调用工具，每步实时上报状态；
  critique_node 在失败时调用模型生成补救步骤（最多 agent_max_replans 轮）；
  respond_node 汇总结果流式作答，并把失败/降级如实写进回答。
"""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any

from sqlalchemy import func, select

from app.agent.prompts import (
    PLANNER_HEADER,
    PLANNER_RULES,
    REPAIR_SYSTEM,
    RESPONDER_CITATIONS,
    RESPONDER_HEADER,
    RESPONDER_RESULTS,
    RESPONDER_RULES,
    RESPONDER_WARNINGS,
)
from app.agent.state import AgentState
from app.agent.tools import TOOLS, ToolContext, catalog_text, emit_event, run_tool
from app.core.config import settings
from app.models.knowledge import KnowledgeDocument
from app.services.llm import generate_json, stream_text
from app.services.memory import MemoryBundle
from app.utils.jsonx import as_int, as_str, extract_json
from app.utils.logx import brief
from app.utils.text import truncate

logger = logging.getLogger(__name__)

TOOL_TITLES = {
    "knowledge_search": "检索知识库",
    "quiz_generate": "生成测验",
    "study_plan_create": "制定学习计划",
    "progress_report": "汇总学习进度",
    "mistake_book": "查看错题本",
    "calculator": "精确计算",
}


# --------------------------------------------------------------------------- #
# 通用小工具
# --------------------------------------------------------------------------- #
def _compact(value: Any, depth: int = 0, max_str: int = 500) -> Any:
    """把工具结果压缩成适合放进 prompt / 数据库的形态。"""
    if depth > 3:
        return "…"
    if isinstance(value, str):
        return truncate(value, max_str)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_compact(item, depth + 1, max_str) for item in value[:8]]
    if isinstance(value, dict):
        return {str(key): _compact(item, depth + 1, max_str) for key, item in list(value.items())[:16]}
    return str(value)[:max_str]


def _preview(data: dict[str, Any]) -> dict[str, Any]:
    """给前端/数据库的精简结果，避免把整篇原文塞进 messages.meta。"""
    return _compact(data, max_str=220)


def _normalize_steps(raw: Any, start_id: int = 1) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw_steps = raw.get("steps")
    elif isinstance(raw, list):
        raw_steps = raw
    else:
        raw_steps = None
    if not isinstance(raw_steps, list):
        return []

    steps: list[dict[str, Any]] = []
    for item in raw_steps[:5]:
        if not isinstance(item, dict):
            continue
        tool = as_str(item.get("tool")).strip()
        if tool not in TOOLS:
            logger.info("忽略未知工具：%s", tool)
            continue
        args = item.get("args")
        if isinstance(args, str):
            parsed = extract_json(args)
            args = parsed if isinstance(parsed, dict) else {}
        if not isinstance(args, dict):
            args = {}
        steps.append(
            {
                "id": start_id + len(steps),
                "title": truncate(as_str(item.get("title")) or TOOL_TITLES.get(tool, tool), 24),
                "tool": tool,
                "args": args,
                "reason": truncate(as_str(item.get("reason")), 120),
                "status": "pending",
            }
        )
    return steps


def _normalize_plan(raw: Any, query: str) -> dict[str, Any] | None:
    if raw is None:
        return None
    thought = as_str(raw.get("thought")) if isinstance(raw, dict) else ""
    steps = _normalize_steps(raw, start_id=1)
    return {
        "goal": query[:120],
        "thought": thought or "根据需求选择直接作答或调用工具",
        "steps": steps,
    }


def _history_text(memory: MemoryBundle, limit: int = 6) -> str:
    rows = memory.history[-limit:]
    if not rows:
        return "（无）"
    lines = []
    for row in rows:
        role = "用户" if row["role"] == "user" else "助理"
        lines.append(f"{role}：{truncate(row['content'], 160)}")
    return "\n".join(lines)


async def _kb_stats(db, user_id: int) -> tuple[int, str]:
    doc_count = await db.scalar(
        select(func.count())
        .select_from(KnowledgeDocument)
        .where(KnowledgeDocument.user_id == user_id, KnowledgeDocument.status == "ready")
    ) or 0
    if doc_count:
        return doc_count, f"用户已上传 {doc_count} 份可用资料（课件 / 笔记 / PDF），可以检索引用。"
    return 0, "知识库为空：用户尚未上传任何资料，不要调用 knowledge_search，回答时也不要假装引用过资料。"


# --------------------------------------------------------------------------- #
# 1. 规划
# --------------------------------------------------------------------------- #
async def plan_node(state: AgentState) -> dict[str, Any]:
    emitter = state.get("emitter")
    await emit_event(emitter, "stage", {"stage": "planning", "text": "正在拆解任务…"})

    db = state["db"]
    user_id = state["user_id"]
    query = state["query"]
    memory: MemoryBundle = state.get("memory") or MemoryBundle()

    doc_count, kb_info = await _kb_stats(db, user_id)
    system_prompt = PLANNER_HEADER + catalog_text() + PLANNER_RULES + "\n## 用户上下文\n" + memory.to_prompt() + "\n\n## 知识库状态\n" + kb_info
    user_prompt = (
        f"## 用户问题\n{query}\n\n"
        f"## 最近对话\n{_history_text(memory)}\n\n"
        f"## 今天日期\n{date.today().isoformat()}\n\n"
        "请输出规划 JSON。"
    )

    raw = await generate_json(system_prompt, user_prompt, temperature=0.1, retries=1)
    plan = _normalize_plan(raw, query)
    warnings: list[str] = []

    if plan is None:
        plan = {
            "goal": query[:120],
            "thought": "规划模型暂时不可用，本轮直接作答",
            "steps": [],
        }
        warnings.append("规划模块降级：本轮未调用工具，直接作答")
        logger.warning("【规划】模型未返回合法计划，降级为直接作答：%s", truncate(query, 80))

    if doc_count == 0:
        kept = [step for step in plan["steps"] if step["tool"] != "knowledge_search"]
        if len(kept) != len(plan["steps"]):
            plan["steps"] = kept
            warnings.append("知识库为空，已自动跳过检索步骤")
            notice = "知识库为空，已自动跳过检索步骤，本轮将使用通用知识回答"
        else:
            warnings.append("知识库为空，本轮基于通用知识回答，不会引用资料")
            notice = warnings[-1]
        logger.warning("【规划】知识库为空：%s", notice)
        await emit_event(emitter, "warning", {"message": notice})

    plan["steps"] = _normalize_steps(plan["steps"], start_id=1)

    logger.info(
        "【规划】完成：%d 个步骤 | thought=%s",
        len(plan["steps"]),
        truncate(str(plan.get("thought", "")), 100),
    )
    for step in plan["steps"]:
        logger.info(
            "【规划】步骤 %d：%s → %s | args=%s | 理由=%s",
            step["id"],
            step["title"],
            step["tool"],
            brief(step.get("args") or {}, 200),
            step.get("reason") or "-",
        )
    if not plan["steps"]:
        logger.info("【规划】无需调用工具，本轮直接回答")

    await emit_event(
        emitter,
        "plan",
        {
            "thought": plan.get("thought", ""),
            "steps": plan["steps"],
            "warnings": warnings,
        },
    )
    return {"plan": plan, "warnings": warnings, "step_results": []}


# --------------------------------------------------------------------------- #
# 2. 执行
# --------------------------------------------------------------------------- #
async def execute_node(state: AgentState) -> dict[str, Any]:
    plan = state.get("plan") or {"steps": []}
    results: list[dict[str, Any]] = list(state.get("step_results") or [])
    processed = {item["step_id"] for item in results}
    if not plan.get("steps"):
        return {"step_results": results}

    pending = [step for step in plan["steps"] if step["id"] not in processed]
    if not pending:
        return {"step_results": results}
    logger.info("【执行】开始：本轮 %d 个步骤待执行", len(pending))

    emitter = state.get("emitter")
    ctx = ToolContext(
        db=state["db"],
        user_id=state["user_id"],
        conversation_id=state.get("conversation_id"),
        emitter=emitter,
    )

    for step in plan["steps"]:
        if step["id"] in processed:
            continue
        logger.info(
            "【执行】步骤 %d 开始：%s（工具 %s）args=%s",
            step["id"],
            step["title"],
            step["tool"],
            brief(step.get("args") or {}, 220),
        )
        await emit_event(
            emitter,
            "step",
            {
                "id": step["id"],
                "status": "running",
                "title": step["title"],
                "tool": step["tool"],
                "args": step["args"],
            },
        )

        outcome = await run_tool(
            step["tool"],
            step.get("args") or {},
            ctx,
            timeout=settings.tool_timeout_seconds,
        )

        record = {
            "step_id": step["id"],
            "title": step["title"],
            "tool": step["tool"],
            "args": step["args"],
            "status": "success" if outcome["ok"] else "failed",
            "ok": bool(outcome["ok"]),
            "summary": outcome["summary"],
            "error": outcome["error"],
            "hint": outcome["hint"],
            "latency_ms": outcome["latency_ms"],
            "attempts": outcome.get("attempts", 1),
            "data": outcome["data"],
            "preview": _preview(outcome["data"]),
        }
        results.append(record)

        if record["ok"]:
            logger.info(
                "【执行】步骤 %d 成功：%dms，尝试 %d 次，%s",
                step["id"],
                record["latency_ms"],
                record["attempts"],
                record["summary"],
            )
        else:
            logger.warning(
                "【执行】步骤 %d 失败：%dms，尝试 %d 次，%s | hint=%s",
                step["id"],
                record["latency_ms"],
                record["attempts"],
                record["error"] or "未说明原因",
                record["hint"] or "-",
            )

        await emit_event(
            emitter,
            "step",
            {
                "id": step["id"],
                "status": record["status"],
                "title": step["title"],
                "tool": step["tool"],
                "summary": record["summary"],
                "error": record["error"],
                "hint": record["hint"],
                "latency_ms": record["latency_ms"],
                "attempts": record["attempts"],
                "preview": record["preview"],
                "artifact": outcome["data"].get("artifact") if isinstance(outcome["data"], dict) else None,
            },
        )

        if not outcome["ok"]:
            await emit_event(
                emitter,
                "warning",
                {"message": f"「{step['title']}」执行失败：{outcome['error']}"},
            )
        if isinstance(outcome["data"], dict) and outcome["data"].get("artifact"):
            logger.info("【执行】步骤 %d 产出物：%s", step["id"], brief(outcome["data"]["artifact"], 200))
            await emit_event(emitter, "artifact", outcome["data"]["artifact"])

    return {"step_results": results}


# --------------------------------------------------------------------------- #
# 3. 自检 / 修复
# --------------------------------------------------------------------------- #
async def critique_node(state: AgentState) -> dict[str, Any]:
    results: list[dict[str, Any]] = state.get("step_results") or []
    failed = [item for item in results if not item.get("ok")]
    warnings: list[str] = list(state.get("warnings") or [])

    if not failed:
        logger.info("【自检】全部 %d 个步骤成功，无需修复", len(results))
        return {"should_continue": False, "warnings": warnings}

    replans = as_int(state.get("replans"), 0)
    if replans >= settings.agent_max_replans:
        logger.warning(
            "【自检】失败 %d 个步骤，但已达到修复上限（%d 轮），停止修复",
            len(failed),
            settings.agent_max_replans,
        )
        warnings.append("已达到自动修复次数上限，将在回答中说明未完成的部分")
        return {"should_continue": False, "warnings": warnings}

    logger.warning(
        "【自检】失败 %d/%d 个步骤，开始第 %d/%d 轮修复：%s",
        len(failed),
        len(results),
        replans + 1,
        settings.agent_max_replans,
        brief([{"step": item["step_id"], "tool": item["tool"], "error": item["error"]} for item in failed], 260),
    )

    emitter = state.get("emitter")
    await emit_event(emitter, "stage", {"stage": "repairing", "text": "工具执行异常，正在自我修复…"})

    plan = state.get("plan") or {"steps": []}
    failure_text = "\n".join(
        f"- 步骤「{item['title']}」({item['tool']}) 失败：{item['error']}；建议：{item['hint'] or '无'}"
        for item in failed
    )
    done_text = "\n".join(
        f"- 步骤「{item['title']}」成功：{item['summary']}" for item in results if item.get("ok")
    )
    user_prompt = (
        f"原始需求：{state['query']}\n\n"
        f"原计划：{json.dumps(_compact(plan), ensure_ascii=False)}\n\n"
        f"失败步骤：\n{failure_text}\n\n"
        f"已完成：\n{done_text or '无'}"
    )

    raw = await generate_json(REPAIR_SYSTEM, user_prompt, temperature=0.1, retries=1)
    max_id = max([step["id"] for step in plan.get("steps", [])] or [0])
    steps = _normalize_steps(raw, start_id=max_id + 1)

    if not steps:
        logger.warning("【自检】修复模型未给出可用步骤，停止自动修复")
        warnings.append("工具失败后未能自动生成补救方案，会在回答中如实说明")
        await emit_event(emitter, "warning", {"message": warnings[-1]})
        return {"should_continue": False, "warnings": warnings}

    reason = as_str(raw.get("thought")) if isinstance(raw, dict) else "自动调整计划"
    logger.info("【自检】生成修复方案：新增 %d 步 | 原因=%s", len(steps), truncate(reason, 100))
    for step in steps:
        logger.info(
            "【自检】修复步骤 %d：%s → %s args=%s",
            step["id"],
            step["title"],
            step["tool"],
            brief(step.get("args") or {}, 200),
        )

    merged = {**plan, "steps": plan.get("steps", []) + steps}
    await emit_event(
        emitter,
        "replan",
        {
            "steps": steps,
            "reason": reason,
        },
    )
    return {
        "plan": merged,
        "replans": replans + 1,
        "should_continue": True,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# 4. 回答
# --------------------------------------------------------------------------- #
def _build_citations(results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[tuple, int]]:
    citations: list[dict[str, Any]] = []
    mapping: dict[tuple, int] = {}
    for record in results:
        if record.get("tool") != "knowledge_search" or not record.get("ok"):
            continue
        for item in (record.get("data") or {}).get("results", []):
            index = len(citations) + 1
            mapping[(record["step_id"], item.get("ref"))] = index
            citations.append(
                {
                    "ref": index,
                    "source": item.get("source", "未知文档"),
                    "page": item.get("page", 0),
                    "snippet": truncate(item.get("content", ""), 240),
                    "score": item.get("score", 0),
                    "step_id": record["step_id"],
                }
            )
    return citations, mapping


def _format_citations(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return "（本轮没有引用知识库）"
    lines = []
    for item in citations:
        page = f" 第 {item['page']} 页" if item.get("page") else ""
        lines.append(f"[{item['ref']}] 《{item['source']}》{page}：{truncate(item['snippet'], 260)}")
    return "\n".join(lines)


def _format_results(results: list[dict[str, Any]], mapping: dict[tuple, int]) -> str:
    if not results:
        return "（本轮未调用工具，请直接基于你的知识与用户上下文回答）"
    blocks = []
    for record in results:
        head = f"### 步骤 {record['step_id']}：{record['title']}（工具 {record['tool']}，{'成功' if record['ok'] else '失败'}）"
        if not record["ok"]:
            blocks.append(head + f"\n错误：{record['error']}\n建议：{record['hint'] or '无'}")
            continue
        data = record.get("data") or {}
        if record["tool"] == "knowledge_search":
            lines = []
            for item in data.get("results", []):
                ref = mapping.get((record["step_id"], item.get("ref")), item.get("ref"))
                page = f"第 {item['page']} 页" if item.get("page") else ""
                lines.append(f"[{ref}] 《{item['source']}》{page}：{truncate(item.get('content', ''), 500)}")
            blocks.append(head + "\n" + ("\n".join(lines) if lines else "未检索到相关片段"))
        else:
            blocks.append(head + "\n" + json.dumps(_compact(data, max_str=400), ensure_ascii=False))
    return "\n\n".join(blocks)


def _fallback_answer(results: list[dict[str, Any]], warnings: list[str]) -> str:
    lines = ["## 本轮执行结果", ""]
    if results:
        for record in results:
            icon = "✅" if record["ok"] else "⚠️"
            detail = record["summary"] if record["ok"] else (record["error"] or "执行失败")
            lines.append(f"- {icon} **{record['title']}**：{detail}")
    else:
        lines.append("- 本轮没有调用工具")
    if warnings:
        lines += ["", "## 需要说明", ""] + [f"- {item}" for item in warnings]
    lines += [
        "",
        "> **下一步**：回答生成服务当前不稳定，你可以稍后重试；已生成的计划与题目都已保存，不会丢失。",
    ]
    return "\n".join(lines)


async def respond_node(state: AgentState) -> dict[str, Any]:
    emitter = state.get("emitter")
    await emit_event(emitter, "stage", {"stage": "answering", "text": "正在组织回答…"})

    results: list[dict[str, Any]] = state.get("step_results") or []
    citations, mapping = _build_citations(results)
    logger.info(
        "【回答】开始生成：工具结果 %d 条，引用 %d 条，历史消息 %d 条",
        len(results),
        len(citations),
        len((state.get("memory") or MemoryBundle()).history),
    )
    await emit_event(emitter, "citations", {"citations": citations})

    warnings: list[str] = list(state.get("warnings") or [])
    for record in results:
        data = record.get("data") or {}
        if not record.get("ok"):
            warnings.append(f"「{record['title']}」执行失败：{record.get('error') or '未知错误'}")
        elif record.get("tool") == "knowledge_search" and data.get("found") == 0:
            warnings.append("知识库中未检索到与问题相关的内容，本轮未引用资料")
        elif record.get("tool") == "study_plan_create" and data.get("degraded"):
            warnings.append("学习计划由保底模板生成，建议用户确认后再调整")
        elif record.get("tool") == "quiz_generate" and not data.get("grounded"):
            warnings.append("出题未使用知识库资料，题目基于通用知识")
    warnings = list(dict.fromkeys(warnings))

    memory: MemoryBundle = state.get("memory") or MemoryBundle()
    system_prompt = (
        RESPONDER_HEADER
        + memory.to_prompt()
        + RESPONDER_RESULTS
        + _format_results(results, mapping)
        + RESPONDER_WARNINGS
        + ("\n".join(f"- {item}" for item in warnings) if warnings else "（无）")
        + RESPONDER_CITATIONS
        + _format_citations(citations)
        + RESPONDER_RULES
    )
    user_prompt = (
        f"用户本轮的问题：{state['query']}\n\n"
        f"今天是 {date.today().isoformat()}。请基于以上信息作答。"
    )

    answer = ""
    try:
        async for delta in stream_text(
            system_prompt,
            user_prompt,
            temperature=0.5,
            history=memory.to_history_messages(),
        ):
            answer += delta
            await emit_event(emitter, "token", {"delta": delta})
    except Exception:  # noqa: BLE001
        logger.exception("流式回答失败")

    if not answer.strip():
        logger.warning("【回答】模型未输出内容，改用本地兜底文案")
        answer = _fallback_answer(results, warnings)
        await emit_event(emitter, "token", {"delta": answer})

    if warnings:
        await emit_event(emitter, "warning", {"messages": warnings})

    logger.info("【回答】完成：%d 字，告警 %d 条", len(answer), len(warnings))
    return {"answer": answer, "citations": citations, "warnings": warnings}
