"""学习计划工具：把目标拆成周计划 + 每日任务并落库。"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

from sqlalchemy import select

from app.agent.tools.base import ToolContext, ToolError, ToolResult
from app.agent.tools.registry import register
from app.models.study import KnowledgePoint, StudyGoal, StudyPlan, StudyTask
from app.services.llm import generate_json
from app.utils.jsonx import as_int, as_str
from app.utils.text import truncate

logger = logging.getLogger(__name__)

PLAN_SYSTEM = """你是一位务实的学习规划师，擅长把模糊的目标拆成可执行、可持续的每日任务。

只输出 JSON，不要解释、不要代码块：
{
  "overview": "一句话总览，说明节奏与策略",
  "weeks": [
    {
      "week": 1,
      "title": "本周主题（不超过 14 字）",
      "focus": "本周重点与方法（不超过 40 字）",
      "tasks": [
        {"day": 1, "title": "任务标题（不超过 20 字）", "detail": "具体做什么、做到什么程度", "minutes": 30}
      ]
    }
  ]
}

硬性要求：
1. day 从 1 开始连续编号，覆盖全部天数，不要跳号；
2. 每天任务总时长接近用户给定的每日可投入时间，可拆成 1~2 条；
3. 任务必须可验证（例如"完成第 3 章课后题 1-8 题"），不要写"好好学习"；
4. 按"理解 → 练习 → 复盘 → 检测"的节奏安排，每 7 天安排一次复盘；
5. 总任务数不超过 90 条。"""

FALLBACK_THEMES = [
    ("搭建框架", "通读目录与绪论，画出知识框架图"),
    ("核心概念", "精读核心概念，用自己的话写一遍定义"),
    ("例题推导", "跟着例题完整推导一遍，遮住答案重做"),
    ("专项练习", "完成对应章节基础题，标记不会的题"),
    ("错题复盘", "整理今天做错的题，写出错误原因"),
    ("综合检测", "限时完成一套小测，记录得分"),
    ("周复盘", "回看本周笔记，更新知识框架与薄弱点"),
]


def _normalize(raw, duration_days: int, daily_minutes: int) -> dict | None:
    if not isinstance(raw, dict):
        return None
    weeks_raw = raw.get("weeks")
    if not isinstance(weeks_raw, list) or not weeks_raw:
        return None

    weeks: list[dict] = []
    day_cursor = 1
    for index, week in enumerate(weeks_raw, start=1):
        if not isinstance(week, dict):
            continue
        tasks_raw = week.get("tasks")
        if not isinstance(tasks_raw, list):
            continue
        tasks: list[dict] = []
        for task in tasks_raw:
            if not isinstance(task, dict):
                continue
            title = as_str(task.get("title"))
            if not title:
                continue
            day_value = as_int(task.get("day"), day_cursor, minimum=1, maximum=duration_days)
            tasks.append(
                {
                    "day": day_value,
                    "title": title[:60],
                    "detail": truncate(as_str(task.get("detail")), 200),
                    "minutes": as_int(task.get("minutes"), daily_minutes, minimum=5, maximum=240),
                }
            )
            day_cursor = max(day_cursor, day_value + 1)
            if len(tasks) >= 12:
                break
        if tasks:
            weeks.append(
                {
                    "week": as_int(week.get("week"), index, minimum=1, maximum=52),
                    "title": as_str(week.get("title"), f"第 {index} 周")[:40],
                    "focus": truncate(as_str(week.get("focus")), 120),
                    "tasks": tasks,
                }
            )
        if day_cursor > duration_days or sum(len(w["tasks"]) for w in weeks) >= 90:
            break

    if not weeks:
        return None
    return {"overview": truncate(as_str(raw.get("overview")), 200), "weeks": weeks}


def _fallback_plan(goal: str, duration_days: int, daily_minutes: int) -> dict:
    """模型不可用时的确定性兜底：保证计划一定能生成。"""
    weeks: list[dict] = []
    total_weeks = max(1, math.ceil(duration_days / 7))
    for week_index in range(1, total_weeks + 1):
        tasks = []
        for offset in range(7):
            day = (week_index - 1) * 7 + offset + 1
            if day > duration_days:
                break
            theme, detail = FALLBACK_THEMES[(day - 1) % len(FALLBACK_THEMES)]
            tasks.append(
                {
                    "day": day,
                    "title": f"{theme}：{goal[:14]}",
                    "detail": detail,
                    "minutes": daily_minutes,
                }
            )
        if tasks:
            weeks.append(
                {
                    "week": week_index,
                    "title": f"第 {week_index} 周",
                    "focus": "按「理解-练习-复盘」循环推进，重点补齐薄弱环节",
                    "tasks": tasks,
                }
            )
    return {"overview": "模型规划暂不可用，已按通用学习节奏生成保底计划", "weeks": weeks}


@register(
    "study_plan_create",
    "为用户生成分阶段学习计划，并落库成每日可勾选的任务。"
    "当用户说「帮我制定计划 / 安排学习 / 多久学完 / 每天学多久」时使用；"
    "建议先调用 progress_report 了解现状。",
    {
        "goal": "学习目标，例如「4 周复习高数上册」",
        "duration_days": "总天数，1-60，默认 14",
        "daily_minutes": "每天可投入分钟数，5-240，默认 30",
        "focus": "用户的重点/约束，可为空",
    },
)
async def study_plan_create(
    ctx: ToolContext,
    goal: str = "",
    duration_days: int = 14,
    daily_minutes: int = 30,
    focus: str = "",
) -> ToolResult:
    goal = (goal or "").strip()
    if not goal:
        raise ToolError("缺少学习目标", hint="请告诉我你想在多长时间内达成什么目标")

    duration_days = as_int(duration_days, 14, minimum=1, maximum=60)
    daily_minutes = as_int(daily_minutes, 30, minimum=5, maximum=240)
    focus = (focus or "").strip()

    user_prompt = (
        f"学习目标：{goal}\n"
        f"周期：{duration_days} 天\n"
        f"每天可投入：{daily_minutes} 分钟\n"
        f"重点与约束：{focus or '无特别说明'}\n"
        f"开始日期：{date.today().isoformat()}\n"
        f"请为这 {duration_days} 天排出完整计划。"
    )

    raw = await generate_json(PLAN_SYSTEM, user_prompt, temperature=0.4, retries=2)
    plan_data = _normalize(raw, duration_days, daily_minutes)
    degraded = False
    if plan_data is None:
        degraded = True
        logger.warning("计划生成降级为本地模板")
        plan_data = _fallback_plan(goal, duration_days, daily_minutes)

    # 目标 + 计划 + 任务落库
    target_date = date.today() + timedelta(days=duration_days - 1)
    study_goal = StudyGoal(
        user_id=ctx.user_id,
        title=goal[:200],
        description=truncate(focus or plan_data.get("overview", ""), 500),
        target_date=target_date,
        daily_minutes=daily_minutes,
        status="active",
    )
    ctx.db.add(study_goal)
    await ctx.db.flush()

    tasks_created: list[StudyTask] = []
    weeks_payload = []
    for week in plan_data["weeks"]:
        plan_row = StudyPlan(
            goal_id=study_goal.id,
            user_id=ctx.user_id,
            week_index=week["week"],
            title=week["title"],
            focus=week["focus"],
            content=week,
        )
        ctx.db.add(plan_row)
        await ctx.db.flush()

        week_days = []
        for task in week["tasks"]:
            task_date = date.today() + timedelta(days=max(0, task["day"] - 1))
            row = StudyTask(
                goal_id=study_goal.id,
                plan_id=plan_row.id,
                user_id=ctx.user_id,
                task_date=task_date,
                title=task["title"],
                detail=task["detail"],
                est_minutes=task["minutes"],
                status="pending",
            )
            ctx.db.add(row)
            tasks_created.append(row)
            week_days.append(
                {
                    "id": None,
                    "date": task_date.isoformat(),
                    "title": task["title"],
                    "minutes": task["minutes"],
                }
            )
        weeks_payload.append(
            {
                "week": week["week"],
                "title": week["title"],
                "focus": week["focus"],
                "tasks": week_days,
            }
        )

    # 知识点占位，便于后续测验更新掌握度
    existing = await ctx.db.scalar(
        select(KnowledgePoint).where(
            KnowledgePoint.user_id == ctx.user_id, KnowledgePoint.name == goal[:200]
        )
    )
    if existing is None:
        ctx.db.add(
            KnowledgePoint(user_id=ctx.user_id, name=goal[:200], subject="学习目标", mastery=0.0)
        )

    try:
        await ctx.db.commit()
        for row in tasks_created:
            await ctx.db.refresh(row)
    except Exception:
        await ctx.db.rollback()
        raise

    today_tasks = [
        {"id": row.id, "title": row.title, "minutes": row.est_minutes, "status": row.status}
        for row in tasks_created
        if row.task_date == date.today()
    ]

    summary = (
        f"已生成《{goal[:24]}》计划：{len(plan_data['weeks'])} 周 / {len(tasks_created)} 个任务，"
        f"每天约 {daily_minutes} 分钟"
    )
    if degraded:
        summary += "（模型规划不可用，已使用保底模板）"

    return ToolResult(
        ok=True,
        data={
            "summary": summary,
            "goal_id": study_goal.id,
            "degraded": degraded,
            "total_tasks": len(tasks_created),
            "today_tasks": today_tasks,
            "weeks": weeks_payload[:6],
            "artifact": {"type": "plan", "goal_id": study_goal.id},
        },
    )
