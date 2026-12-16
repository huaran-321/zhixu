"""学习进度工具：纯数据库聚合，不依赖大模型，结果稳定可复现。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from app.agent.tools.base import ToolContext, ToolResult
from app.agent.tools.registry import register
from app.models.study import (
    KnowledgePoint,
    Mistake,
    QuizAttempt,
    QuizItem,
    StudyGoal,
    StudyTask,
)


@register(
    "progress_report",
    "汇总用户的学习数据：任务完成率、平均掌握度、薄弱知识点、待复习错题、近 7 天正确率、进行中的目标。"
    "当用户询问「我学得怎么样 / 进度 / 薄弱点 / 还要多久」或需要制定/调整计划前使用。",
    {"days": "统计近多少天的练习数据，默认 7"},
)
async def progress_report(ctx: ToolContext, days: int = 7) -> ToolResult:
    days = max(1, min(int(days or 7), 90))
    today = date.today()
    user_id = ctx.user_id

    total_tasks = await ctx.db.scalar(
        select(func.count()).select_from(StudyTask).where(StudyTask.user_id == user_id)
    ) or 0
    done_tasks = await ctx.db.scalar(
        select(func.count())
        .select_from(StudyTask)
        .where(StudyTask.user_id == user_id, StudyTask.status == "done")
    ) or 0

    today_rows = (
        await ctx.db.execute(
            select(StudyTask)
            .where(StudyTask.user_id == user_id, StudyTask.task_date == today)
            .order_by(StudyTask.id)
        )
    ).scalars().all()

    avg_mastery = await ctx.db.scalar(
        select(func.avg(KnowledgePoint.mastery)).where(KnowledgePoint.user_id == user_id)
    )
    avg_mastery = float(avg_mastery or 0.0)

    weak_points = (
        await ctx.db.execute(
            select(KnowledgePoint)
            .where(KnowledgePoint.user_id == user_id, KnowledgePoint.mastery < 0.7)
            .order_by(KnowledgePoint.mastery.asc(), KnowledgePoint.id.desc())
            .limit(5)
        )
    ).scalars().all()

    due_mistakes = await ctx.db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(
            Mistake.user_id == user_id,
            Mistake.resolved.is_(False),
            Mistake.next_review_at <= today,
        )
    ) or 0

    since = datetime.now(timezone.utc) - timedelta(days=days)
    attempt_total = await ctx.db.scalar(
        select(func.count())
        .select_from(QuizAttempt)
        .where(QuizAttempt.user_id == user_id, QuizAttempt.created_at >= since)
    ) or 0
    attempt_correct = await ctx.db.scalar(
        select(func.count())
        .select_from(QuizAttempt)
        .where(
            QuizAttempt.user_id == user_id,
            QuizAttempt.created_at >= since,
            QuizAttempt.is_correct.is_(True),
        )
    ) or 0
    accuracy = (attempt_correct / attempt_total) if attempt_total else None

    goals = (
        await ctx.db.execute(
            select(StudyGoal)
            .where(StudyGoal.user_id == user_id, StudyGoal.status == "active")
            .order_by(StudyGoal.id.desc())
            .limit(3)
        )
    ).scalars().all()

    goal_payload = []
    for goal in goals:
        goal_total = await ctx.db.scalar(
            select(func.count()).select_from(StudyTask).where(StudyTask.goal_id == goal.id)
        ) or 0
        goal_done = await ctx.db.scalar(
            select(func.count())
            .select_from(StudyTask)
            .where(StudyTask.goal_id == goal.id, StudyTask.status == "done")
        ) or 0
        goal_payload.append(
            {
                "id": goal.id,
                "title": goal.title,
                "target_date": goal.target_date.isoformat() if goal.target_date else None,
                "progress": round(goal_done / goal_total, 2) if goal_total else 0.0,
                "done": goal_done,
                "total": goal_total,
            }
        )

    completion = round(done_tasks / total_tasks, 2) if total_tasks else 0.0
    summary_parts = [f"任务完成 {done_tasks}/{total_tasks}"]
    summary_parts.append(f"平均掌握度 {avg_mastery:.0%}")
    if due_mistakes:
        summary_parts.append(f"{due_mistakes} 道错题待复习")
    if accuracy is not None:
        summary_parts.append(f"近 {days} 天正确率 {accuracy:.0%}")

    return ToolResult(
        ok=True,
        data={
            "summary": "，".join(summary_parts),
            "completion_rate": completion,
            "total_tasks": total_tasks,
            "done_tasks": done_tasks,
            "average_mastery": round(avg_mastery, 3),
            "due_mistakes": due_mistakes,
            "recent_accuracy": None if accuracy is None else round(accuracy, 3),
            "recent_attempts": attempt_total,
            "weak_points": [
                {"name": point.name, "mastery": round(point.mastery, 3)} for point in weak_points
            ],
            "today_tasks": [
                {
                    "id": row.id,
                    "title": row.title,
                    "minutes": row.est_minutes,
                    "status": row.status,
                }
                for row in today_rows
            ],
            "goals": goal_payload,
        },
    )
