"""调试 RAG 检索。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.db.session import AsyncSessionLocal, dispose_engine  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import vector_store  # noqa: E402
from app.services.embeddings import embedding_service  # noqa: E402
from app.services.rag import retrieve  # noqa: E402


async def main() -> None:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "demo@zhixu.ai"))
        print("user_id:", user.id)

        vec = await embedding_service.embed_query("复合函数求导 易错点")
        print("embedding dim:", len(vec), "degraded:", embedding_service.degraded)

        store = vector_store.vector_store
        points = await store.search("zhixu_knowledge", vec, user.id, limit=10)
        print("qdrant points:", len(points))
        for p in points[:5]:
            print(
                "  score=",
                round(p.get("score", 0), 4),
                "payload keys=",
                list(p.get("payload", {}).keys()),
            )

        hits = await retrieve(db, user.id, "复合函数求导 易错点", top_k=6)
        print("retrieve hits:", len(hits))
        for h in hits:
            print(
                "  ",
                round(h["score"], 4),
                h["source"],
                h["page"],
                h["content"][:50].replace("\n", " "),
            )

    await vector_store.vector_store.close()
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
