"""Qdrant 向量库封装（异步）。"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import uuid4

from qdrant_client import AsyncQdrantClient, models

from app.core.config import settings

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self) -> None:
        self.client = AsyncQdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key or None,
            timeout=30,
        )
        self._ready = False
        self._lock = asyncio.Lock()

    async def ensure_collections(self) -> None:
        if self._ready:
            return
        async with self._lock:
            if self._ready:
                return
            for name in (
                settings.qdrant_knowledge_collection,
                settings.qdrant_memory_collection,
            ):
                try:
                    exists = await self.client.collection_exists(name)
                    if not exists:
                        await self.client.create_collection(
                            collection_name=name,
                            vectors_config=models.VectorParams(
                                size=settings.embedding_dim,
                                distance=models.Distance.COSINE,
                            ),
                        )
                        logger.info("已创建 Qdrant collection: %s", name)
                except Exception as exc:  # noqa: BLE001
                    logger.error("初始化 Qdrant collection %s 失败：%s", name, exc)
                    raise
            self._ready = True

    async def health(self) -> bool:
        try:
            await self.client.get_collections()
            return True
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _user_filter(user_id: int, extra: dict[str, Any] | None = None) -> models.Filter:
        must: list[models.Condition] = [
            models.FieldCondition(key="user_id", match=models.MatchValue(value=int(user_id)))
        ]
        for key, value in (extra or {}).items():
            must.append(models.FieldCondition(key=key, match=models.MatchValue(value=value)))
        return models.Filter(must=must)

    async def upsert(
        self,
        collection: str,
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
        ids: list[str] | None = None,
    ) -> list[str]:
        await self.ensure_collections()
        point_ids = ids or [str(uuid4()) for _ in vectors]
        points = [
            models.PointStruct(id=point_id, vector=vector, payload=payload)
            for point_id, vector, payload in zip(point_ids, vectors, payloads, strict=True)
        ]
        if points:
            await self.client.upsert(collection_name=collection, points=points, wait=True)
        return point_ids

    async def search(
        self,
        collection: str,
        vector: list[float],
        user_id: int,
        limit: int = 8,
        extra_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        await self.ensure_collections()
        query_filter = self._user_filter(user_id, extra_filter)
        response = await self.client.query_points(
            collection_name=collection,
            query=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        return [
            {"id": str(point.id), "score": float(point.score), "payload": point.payload or {}}
            for point in response.points
        ]

    async def delete_by_document(self, user_id: int, document_id: int) -> None:
        await self.ensure_collections()
        await self.client.delete(
            collection_name=settings.qdrant_knowledge_collection,
            points_selector=models.FilterSelector(
                filter=self._user_filter(user_id, {"document_id": int(document_id)})
            ),
            wait=True,
        )

    async def count(self, collection: str, user_id: int) -> int:
        try:
            await self.ensure_collections()
            result = await self.client.count(
                collection_name=collection,
                count_filter=self._user_filter(user_id),
                exact=True,
            )
            return int(result.count)
        except Exception:  # noqa: BLE001
            return 0

    async def close(self) -> None:
        try:
            await self.client.close()
        except Exception:  # noqa: BLE001
            pass


vector_store = VectorStore()
