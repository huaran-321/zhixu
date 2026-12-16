"""测验工具：基于知识库或主题生成单选题并落库。"""

from __future__ import annotations

import logging

from sqlalchemy import select

from app.agent.tools.base import ToolContext, ToolError, ToolResult
from app.agent.tools.registry import register
from app.models.study import KnowledgePoint, QuizItem
from app.services.llm import generate_json
from app.services.rag import retrieve
from app.utils.jsonx import as_bool, as_int, as_str
from app.utils.text import truncate

logger = logging.getLogger(__name__)

QUIZ_SYSTEM = """你是一位经验丰富的命题老师，负责根据给定材料与主题出单项选择题。

只输出 JSON 数组，不要任何解释、不要代码块：
[
  {
    "question": "题干，可包含公式",
    "options": ["A. 选项1", "B. 选项2", "C. 选项3", "D. 选项4"],
    "answer": "A",
    "explanation": "解析：说明为什么选它，并指出其它选项的易错点",
    "knowledge_point": "考查的知识点（不超过 20 字）",
    "difficulty": "easy"
  }
]

硬性要求：
1. 每题恰好 4 个选项，按 A/B/C/D 顺序书写；
2. answer 只能是 A、B、C、D 之一；
3. 干扰项必须合理，不能出现"以上都对"这类偷懒选项；
4. 严格基于参考材料；材料未覆盖的内容不要编造；
5. 难度只能是 easy / medium / hard。"""

DIFFICULTY_LABEL = {"easy": "基础", "medium": "中等", "hard": "较难"}


def _normalize_questions(raw, count: int) -> list[dict]:
    if isinstance(raw, dict):
        raw = raw.get("questions") or raw.get("items") or []
    if not isinstance(raw, list):
        return []

    cleaned: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        question = as_str(item.get("question") or item.get("title"))
        options = item.get("options")
        answer = as_str(item.get("answer")).upper()[:1]
        if not question or not isinstance(options, list) or len(options) != 4 or answer not in "ABCD":
            continue
        if question[:30] in seen:
            continue
        seen.add(question[:30])

        normalized_options = []
        for index, option in enumerate(options):
            label = "ABCD"[index]
            text = as_str(option)
            if not text:
                text = f"选项{label}"
            if text[:2].upper() in {f"{label}.", f"{label}、", f"{label} "}:
                text = text[2:].strip()
            normalized_options.append(f"{label}. {text}")

        difficulty = as_str(item.get("difficulty"), "medium").lower()
        if difficulty not in DIFFICULTY_LABEL:
            difficulty = "medium"

        cleaned.append(
            {
                "question": question,
                "options": normalized_options,
                "answer": answer,
                "explanation": as_str(item.get("explanation"), "暂无解析"),
                "knowledge_point": as_str(item.get("knowledge_point"), "综合")[:40],
                "difficulty": difficulty,
            }
        )
        if len(cleaned) >= count:
            break
    return cleaned


@register(
    "quiz_generate",
    "根据主题或知识库资料生成单选题并保存到题库，用户可前往「测验」页作答与看解析。"
    "当用户要求出题、测验、练习、自测、刷题时使用。",
    {
        "topic": "出题主题，例如「泰勒展开」「英语六级阅读」",
        "count": "题目数量，1-10，默认 5",
        "difficulty": "easy | medium | hard，默认 medium",
        "use_knowledge": "是否优先基于知识库资料出题，true/false，默认 true",
    },
)
async def quiz_generate(
    ctx: ToolContext,
    topic: str = "",
    count: int = 5,
    difficulty: str = "medium",
    use_knowledge: bool = True,
) -> ToolResult:
    topic = (topic or "").strip()
    if not topic:
        raise ToolError("缺少出题主题", hint="请说明要考什么知识点")

    count = as_int(count, 5, minimum=1, maximum=10)
    difficulty = (difficulty or "medium").lower()
    if difficulty not in DIFFICULTY_LABEL:
        difficulty = "medium"
    use_knowledge = as_bool(use_knowledge, True)

    grounded = False
    material = ""
    if use_knowledge:
        hits = await retrieve(ctx.db, ctx.user_id, topic, top_k=5)
        if hits:
            grounded = True
            material = "\n\n".join(
                f"【资料{i + 1}·{hit['source']}】\n{truncate(hit['content'], 900)}"
                for i, hit in enumerate(hits)
            )

    user_prompt = (
        f"主题：{topic}\n"
        f"数量：{count} 题\n"
        f"难度：{DIFFICULTY_LABEL[difficulty]}\n"
        f"参考材料：\n{material or '（知识库中没有相关资料，请基于可靠的通用知识命题，确保事实准确）'}"
    )

    raw = await generate_json(QUIZ_SYSTEM, user_prompt, temperature=0.5, retries=2)
    questions = _normalize_questions(raw, count)
    if not questions:
        raise ToolError(
            "题目生成失败，模型未返回合法结构",
            hint="可以换一个更具体的主题重试，或减少题目数量",
            retryable=True,
        )

    # 知识点复用 / 创建
    names = list({q["knowledge_point"] for q in questions})
    existing = (
        await ctx.db.execute(
            select(KnowledgePoint).where(
                KnowledgePoint.user_id == ctx.user_id, KnowledgePoint.name.in_(names)
            )
        )
    ).scalars().all()
    point_map = {point.name: point for point in existing}
    for name in names:
        if name not in point_map:
            point = KnowledgePoint(user_id=ctx.user_id, name=name, subject=topic[:40])
            ctx.db.add(point)
            await ctx.db.flush()
            point_map[name] = point

    items: list[QuizItem] = []
    for question in questions:
        item = QuizItem(
            user_id=ctx.user_id,
            knowledge_point_id=point_map[question["knowledge_point"]].id,
            topic=topic[:200],
            question=question["question"],
            options=question["options"],
            answer=question["answer"],
            explanation=question["explanation"],
            difficulty=question["difficulty"],
            source="知识库" if grounded else "通用知识",
        )
        ctx.db.add(item)
        items.append(item)

    try:
        await ctx.db.commit()
    except Exception:
        await ctx.db.rollback()
        raise

    return ToolResult(
        ok=True,
        data={
            "summary": f"生成 {len(items)} 道题（{DIFFICULTY_LABEL[difficulty]}）"
            + ("，已基于你的资料" if grounded else ""),
            "quiz_ids": [item.id for item in items],
            "grounded": grounded,
            "topic": topic,
            "questions": [
                {
                    "id": item.id,
                    "question": item.question,
                    "options": item.options,
                    "difficulty": item.difficulty,
                    "knowledge_point": question["knowledge_point"],
                }
                for item, question in zip(items, questions, strict=True)
            ],
            "artifact": {"type": "quiz", "quiz_ids": [item.id for item in items]},
        },
    )
