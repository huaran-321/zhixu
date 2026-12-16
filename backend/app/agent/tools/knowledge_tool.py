from __future__ import annotations

from sqlalchemy import func, select

from app.agent.tools.base import ToolContext, ToolError, ToolResult
from app.agent.tools.registry import register
from app.models.knowledge import KnowledgeDocument
from app.services.rag import retrieve
from app.utils.jsonx import as_int


@register(
    "knowledge_search",
    "在用户上传的知识库（课件、笔记、PDF、Word）中做语义检索，返回带文件名与页码的原文片段。"
    "当用户提到「我的资料 / 笔记 / 课件 / 这本书 / 文档里」或需要引用具体资料时使用；"
    "也可以先用它确认知识库是否覆盖某个主题。",
    {"query": "检索问题或关键词（必填）", "top_k": "返回片段数，1-10，默认 6"},
)
async def knowledge_search(
    ctx: ToolContext, query: str = "", top_k: int = 6
) -> ToolResult:
    query = (query or "").strip()
    if not query:
        raise ToolError("缺少检索关键词", hint="请提供具体的问题关键词")

    top_k = as_int(top_k, 6, minimum=1, maximum=10)

    ready_docs = await ctx.db.scalar(
        select(func.count())
        .select_from(KnowledgeDocument)
        .where(
            KnowledgeDocument.user_id == ctx.user_id,
            KnowledgeDocument.status == "ready",
        )
    )
    if not ready_docs:
        raise ToolError(
            "知识库中还没有可用资料",
            hint="请告知用户先上传课件或笔记，并说明本轮改用通用知识回答",
        )

    hits = await retrieve(ctx.db, ctx.user_id, query, top_k=top_k)
    if not hits:
        return ToolResult(
            ok=True,
            data={
                "found": 0,
                "query": query,
                "results": [],
                "summary": "知识库中未检索到相关内容",
            },
        )

    results = [
        {
            "ref": index,
            "content": hit["content"],
            "source": hit["source"],
            "page": hit["page"],
            "heading": hit.get("heading", ""),
            "score": hit["score"],
        }
        for index, hit in enumerate(hits, start=1)
    ]
    sources = {hit["source"] for hit in hits}
    return ToolResult(
        ok=True,
        data={
            "found": len(results),
            "query": query,
            "results": results,
            "summary": f"命中 {len(results)} 个片段，来自 {len(sources)} 份资料",
        },
    )
