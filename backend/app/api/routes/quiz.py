from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.study import KnowledgePoint, Mistake, QuizAttempt, QuizItem
from app.models.user import User
from app.schemas.study import AnswerIn, AnswerOut, MistakeOut, QuizItemOut

router = APIRouter(prefix="/quiz", tags=["测验"])


@router.get("/items", response_model=list[QuizItemOut])
async def list_items(
    limit: int = 40,
    topic: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QuizItemOut]:
    limit = max(1, min(limit, 100))
    stmt = select(QuizItem).where(QuizItem.user_id == user.id)
    if topic:
        stmt = stmt.where(QuizItem.topic.ilike(f"%{topic}%"))
    items = (await db.execute(stmt.order_by(QuizItem.id.desc()).limit(limit))).scalars().all()
    if not items:
        return []

    item_ids = [item.id for item in items]
    point_ids = {item.knowledge_point_id for item in items if item.knowledge_point_id}

    point_map: dict[int, str] = {}
    if point_ids:
        points = (
            await db.execute(select(KnowledgePoint).where(KnowledgePoint.id.in_(point_ids)))
        ).scalars().all()
        point_map = {point.id: point.name for point in points}

    attempts = (
        await db.execute(
            select(QuizAttempt)
            .where(QuizAttempt.quiz_item_id.in_(item_ids), QuizAttempt.user_id == user.id)
            .order_by(QuizAttempt.id.asc())
        )
    ).scalars().all()
    last_attempt: dict[int, QuizAttempt] = {}
    for attempt in attempts:
        last_attempt[attempt.quiz_item_id] = attempt

    result: list[QuizItemOut] = []
    for item in items:
        attempt = last_attempt.get(item.id)
        answered = attempt is not None
        result.append(
            QuizItemOut(
                id=item.id,
                topic=item.topic,
                question=item.question,
                options=item.options,
                difficulty=item.difficulty,
                knowledge_point=point_map.get(item.knowledge_point_id or 0),
                answered=answered,
                user_answer=attempt.user_answer if attempt else None,
                is_correct=attempt.is_correct if attempt else None,
                answer=item.answer if answered else None,
                explanation=item.explanation if answered else None,
                created_at=item.created_at,
            )
        )
    return result


@router.post("/items/{item_id}/answer", response_model=AnswerOut)
async def answer_item(
    item_id: int,
    payload: AnswerIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnswerOut:
    item = await db.get(QuizItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="题目不存在")

    user_answer = payload.answer.strip().upper()[:1]
    if user_answer not in {"A", "B", "C", "D"}:
        raise HTTPException(status_code=422, detail="答案必须是 A/B/C/D")

    is_correct = user_answer == item.answer
    now = datetime.now(timezone.utc)
    today = date.today()

    db.add(
        QuizAttempt(
            quiz_item_id=item.id,
            user_id=user.id,
            user_answer=user_answer,
            is_correct=is_correct,
        )
    )

    mastery = 0.0
    if item.knowledge_point_id:
        point = await db.get(KnowledgePoint, item.knowledge_point_id)
        if point is not None:
            point.practice_count += 1
            point.last_reviewed_at = now
            if is_correct:
                point.mastery = min(1.0, point.mastery + 0.12 * (1 - point.mastery))
            else:
                point.mastery = max(0.0, point.mastery - 0.1)
            mastery = round(point.mastery, 3)

    mistake = await db.scalar(
        select(Mistake).where(Mistake.user_id == user.id, Mistake.quiz_item_id == item.id)
    )
    next_review: date | None = None

    if is_correct:
        if mistake is not None:
            mistake.review_count += 1
            mistake.last_review_at = now
            if mistake.review_count >= 2:
                mistake.resolved = True
                next_review = None
            else:
                mistake.next_review_at = today + timedelta(days=3)
                next_review = mistake.next_review_at
    else:
        if mistake is None:
            mistake = Mistake(
                user_id=user.id,
                quiz_item_id=item.id,
                wrong_count=1,
                review_count=0,
                next_review_at=today + timedelta(days=1),
            )
            db.add(mistake)
        else:
            mistake.wrong_count += 1
            mistake.resolved = False
            mistake.next_review_at = today + timedelta(days=1)
        next_review = today + timedelta(days=1)

    await db.commit()

    return AnswerOut(
        is_correct=is_correct,
        correct_answer=item.answer,
        explanation=item.explanation,
        mastery=mastery,
        next_review_at=next_review,
    )


@router.get("/review/due", response_model=list[MistakeOut])
async def due_reviews(
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MistakeOut]:
    limit = max(1, min(limit, 50))
    rows = (
        await db.execute(
            select(Mistake, QuizItem)
            .join(QuizItem, Mistake.quiz_item_id == QuizItem.id)
            .where(
                Mistake.user_id == user.id,
                Mistake.resolved.is_(False),
                Mistake.next_review_at <= date.today(),
            )
            .order_by(Mistake.next_review_at.asc(), Mistake.wrong_count.desc())
            .limit(limit)
        )
    ).all()

    return [
        MistakeOut(
            mistake_id=mistake.id,
            quiz_item_id=item.id,
            topic=item.topic,
            question=item.question,
            options=item.options,
            correct_answer=item.answer,
            explanation=item.explanation,
            wrong_count=mistake.wrong_count,
            review_count=mistake.review_count,
            next_review_at=mistake.next_review_at,
        )
        for mistake, item in rows
    ]


@router.get("/stats")
async def quiz_stats(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    total_items = await db.scalar(
        select(func.count()).select_from(QuizItem).where(QuizItem.user_id == user.id)
    ) or 0
    total_attempts = await db.scalar(
        select(func.count()).select_from(QuizAttempt).where(QuizAttempt.user_id == user.id)
    ) or 0
    correct_attempts = await db.scalar(
        select(func.count())
        .select_from(QuizAttempt)
        .where(QuizAttempt.user_id == user.id, QuizAttempt.is_correct.is_(True))
    ) or 0
    due = await db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(
            Mistake.user_id == user.id,
            Mistake.resolved.is_(False),
            Mistake.next_review_at <= date.today(),
        )
    ) or 0

    return {
        "total_items": total_items,
        "total_attempts": total_attempts,
        "accuracy": round(correct_attempts / total_attempts, 3) if total_attempts else None,
        "due_reviews": due,
    }
