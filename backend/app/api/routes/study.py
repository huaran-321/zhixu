from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.study import (
    KnowledgePoint,
    Mistake,
    QuizAttempt,
    QuizItem,
    StudyGoal,
    StudyPlan,
    StudyTask,
)
from app.models.user import User
from app.schemas.study import TaskUpdate

router = APIRouter(prefix="/study", tags=["学习看板"])

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _task_dict(task: StudyTask) -> dict:
    return {
        "id": task.id,
        "goal_id": task.goal_id,
        "title": task.title,
        "detail": task.detail,
        "est_minutes": task.est_minutes,
        "status": task.status,
        "task_date": task.task_date.isoformat(),
    }


async def _goal_rows(db: AsyncSession, user_id: int) -> list[dict]:
    goals = (
        await db.execute(
            select(StudyGoal)
            .where(StudyGoal.user_id == user_id)
            .order_by(StudyGoal.status.asc(), StudyGoal.id.desc())
            .limit(10)
        )
    ).scalars().all()

    payload = []
    for goal in goals:
        total = await db.scalar(
            select(func.count()).select_from(StudyTask).where(StudyTask.goal_id == goal.id)
        ) or 0
        done = await db.scalar(
            select(func.count())
            .select_from(StudyTask)
            .where(StudyTask.goal_id == goal.id, StudyTask.status == "done")
        ) or 0
        payload.append(
            {
                "id": goal.id,
                "title": goal.title,
                "description": goal.description,
                "target_date": goal.target_date.isoformat() if goal.target_date else None,
                "daily_minutes": goal.daily_minutes,
                "status": goal.status,
                "progress": round(done / total, 3) if total else 0.0,
                "done": done,
                "total": total,
            }
        )
    return payload


async def _streak_days(db: AsyncSession, user_id: int) -> int:
    rows = (
        await db.execute(
            select(StudyTask.task_date)
            .where(StudyTask.user_id == user_id, StudyTask.status == "done")
            .distinct()
        )
    ).scalars().all()
    done_days = set(rows)
    if not done_days:
        return 0
    cursor = date.today()
    if cursor not in done_days:
        cursor = cursor - timedelta(days=1)
    streak = 0
    while cursor in done_days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


@router.get("/dashboard")
async def dashboard(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    today = date.today()
    user_id = user.id

    today_tasks = (
        await db.execute(
            select(StudyTask)
            .where(StudyTask.user_id == user_id, StudyTask.task_date == today)
            .order_by(StudyTask.id)
        )
    ).scalars().all()
    done_today = sum(1 for task in today_tasks if task.status == "done")

    total_tasks = await db.scalar(
        select(func.count()).select_from(StudyTask).where(StudyTask.user_id == user_id)
    ) or 0
    done_tasks = await db.scalar(
        select(func.count())
        .select_from(StudyTask)
        .where(StudyTask.user_id == user_id, StudyTask.status == "done")
    ) or 0

    avg_mastery = await db.scalar(
        select(func.avg(KnowledgePoint.mastery)).where(KnowledgePoint.user_id == user_id)
    )
    avg_mastery = float(avg_mastery or 0.0)

    due_mistakes = await db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(
            Mistake.user_id == user_id,
            Mistake.resolved.is_(False),
            Mistake.next_review_at <= today,
        )
    ) or 0

    total_attempts = await db.scalar(
        select(func.count()).select_from(QuizAttempt).where(QuizAttempt.user_id == user_id)
    ) or 0
    correct_attempts = await db.scalar(
        select(func.count())
        .select_from(QuizAttempt)
        .where(QuizAttempt.user_id == user_id, QuizAttempt.is_correct.is_(True))
    ) or 0

    points = (
        await db.execute(
            select(KnowledgePoint)
            .where(KnowledgePoint.user_id == user_id)
            .order_by(KnowledgePoint.mastery.desc(), KnowledgePoint.id.desc())
            .limit(12)
        )
    ).scalars().all()

    week: list[dict] = []
    week_rows = (
        await db.execute(
            select(StudyTask)
            .where(
                StudyTask.user_id == user_id,
                StudyTask.task_date >= today,
                StudyTask.task_date <= today + timedelta(days=6),
            )
            .order_by(StudyTask.task_date, StudyTask.id)
        )
    ).scalars().all()
    by_date: dict[date, list[StudyTask]] = {}
    for task in week_rows:
        by_date.setdefault(task.task_date, []).append(task)
    for offset in range(7):
        day = today + timedelta(days=offset)
        week.append(
            {
                "date": day.isoformat(),
                "label": WEEKDAY_LABELS[day.weekday()],
                "is_today": offset == 0,
                "tasks": [_task_dict(task) for task in by_date.get(day, [])],
            }
        )

    recent = (
        await db.execute(
            select(QuizAttempt, QuizItem)
            .join(QuizItem, QuizAttempt.quiz_item_id == QuizItem.id)
            .where(QuizAttempt.user_id == user_id)
            .order_by(QuizAttempt.id.desc())
            .limit(6)
        )
    ).all()

    return {
        "stats": {
            "done_today": done_today,
            "today_total": len(today_tasks),
            "total_tasks": total_tasks,
            "done_tasks": done_tasks,
            "completion_rate": round(done_tasks / total_tasks, 3) if total_tasks else 0.0,
            "average_mastery": round(avg_mastery, 3),
            "due_mistakes": due_mistakes,
            "streak_days": await _streak_days(db, user_id),
            "accuracy": round(correct_attempts / total_attempts, 3) if total_attempts else None,
            "total_attempts": total_attempts,
        },
        "today_tasks": [_task_dict(task) for task in today_tasks],
        "week": week,
        "goals": await _goal_rows(db, user_id),
        "mastery": [
            {
                "id": point.id,
                "name": point.name,
                "subject": point.subject,
                "mastery": round(point.mastery, 3),
                "practice_count": point.practice_count,
            }
            for point in points
        ],
        "recent_activity": [
            {
                "id": attempt.id,
                "topic": item.topic,
                "question": item.question,
                "is_correct": attempt.is_correct,
                "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
            }
            for attempt, item in recent
        ],
    }


@router.get("/goals")
async def list_goals(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    return await _goal_rows(db, user.id)


@router.get("/goals/{goal_id}")
async def goal_detail(
    goal_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    goal = await db.get(StudyGoal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(status_code=404, detail="目标不存在")

    plans = (
        await db.execute(
            select(StudyPlan).where(StudyPlan.goal_id == goal.id).order_by(StudyPlan.week_index)
        )
    ).scalars().all()
    tasks = (
        await db.execute(
            select(StudyTask).where(StudyTask.goal_id == goal.id).order_by(StudyTask.task_date, StudyTask.id)
        )
    ).scalars().all()

    tasks_by_plan: dict[int, list[dict]] = {}
    for task in tasks:
        tasks_by_plan.setdefault(task.plan_id or 0, []).append(_task_dict(task))

    return {
        "id": goal.id,
        "title": goal.title,
        "description": goal.description,
        "target_date": goal.target_date.isoformat() if goal.target_date else None,
        "daily_minutes": goal.daily_minutes,
        "status": goal.status,
        "weeks": [
            {
                "week": plan.week_index,
                "title": plan.title,
                "focus": plan.focus,
                "tasks": tasks_by_plan.get(plan.id, []),
            }
            for plan in plans
        ],
    }


@router.get("/tasks")
async def list_tasks(
    days: int = 7,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    days = max(1, min(days, 60))
    today = date.today()
    rows = (
        await db.execute(
            select(StudyTask)
            .where(
                StudyTask.user_id == user.id,
                StudyTask.task_date >= today - timedelta(days=1),
                StudyTask.task_date <= today + timedelta(days=days),
            )
            .order_by(StudyTask.task_date, StudyTask.id)
        )
    ).scalars().all()
    return [_task_dict(task) for task in rows]


@router.patch("/tasks/{task_id}")
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    task = await db.get(StudyTask, task_id)
    if task is None or task.user_id != user.id:
        raise HTTPException(status_code=404, detail="任务不存在")

    task.status = payload.status
    task.completed_at = datetime.now(timezone.utc) if payload.status == "done" else None
    await db.commit()
    await db.refresh(task)
    return _task_dict(task)
