"""错题本工具：查询待复习错题、统计薄弱环节。"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from app.agent.tools.base import ToolContext, ToolResult
from app.agent.tools.registry import register
from app.models.study import Mistake, QuizItem
from app.utils.jsonx import as_bool


@register(
    "mistake_book",
    "查询用户的错题本：待复习错题、错误次数、相关知识点与解析；也可只取统计。"
    "当用户问「我哪些题老错 / 错题本 / 复习错题」时使用。",
    {
        "action": "list 或 stats，默认 list",
        "limit": "返回条数，1-20，默认 8",
        "include_resolved": "是否包含已掌握的错题，true/false，默认 false",
    },
)
async def mistake_book(
    ctx: ToolContext,
    action: str = "list",
    limit: int = 8,
    include_resolved: bool = False,
) -> ToolResult:
    action = (action or "list").lower()
    limit = max(1, min(int(limit or 8), 20))
    include_resolved = as_bool(include_resolved, False)

    base_filters = [Mistake.user_id == ctx.user_id]
    if not include_resolved:
        base_filters.append(Mistake.resolved.is_(False))

    total = await ctx.db.scalar(
        select(func.count()).select_from(Mistake).where(*base_filters)
    ) or 0
    due = await ctx.db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(*base_filters, Mistake.next_review_at <= date.today())
    ) or 0
    resolved = await ctx.db.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(Mistake.user_id == ctx.user_id, Mistake.resolved.is_(True))
    ) or 0

    if action == "stats":
        return ToolResult(
            ok=True,
            data={
                "summary": f"错题本共 {total} 道待掌握，其中 {due} 道今天该复习，已掌握 {resolved} 道",
                "total": total,
                "due": due,
                "resolved": resolved,
            },
        )

    rows = (
        await ctx.db.execute(
            select(Mistake, QuizItem)
            .join(QuizItem, Mistake.quiz_item_id == QuizItem.id)
            .where(*base_filters)
            .order_by(Mistake.next_review_at.asc(), Mistake.wrong_count.desc())
            .limit(limit)
        )
    ).all()

    items = [
        {
            "mistake_id": mistake.id,
            "quiz_item_id": item.id,
            "topic": item.topic,
            "question": item.question,
            "correct_answer": item.answer,
            "explanation": item.explanation[:400],
            "wrong_count": mistake.wrong_count,
            "next_review_at": mistake.next_review_at.isoformat(),
        }
        for mistake, item in rows
    ]

    if not items:
        return ToolResult(
            ok=True,
            data={
                "summary": "错题本目前是空的，继续保持",
                "total": 0,
                "due": 0,
                "items": [],
            },
        )

    return ToolResult(
        ok=True,
        data={
            "summary": f"错题本共 {total} 道待掌握，其中 {due} 道今天该复习",
            "total": total,
            "due": due,
            "items": items,
        },
    )
