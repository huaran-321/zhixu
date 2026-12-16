"""向量化服务：优先调用 SiliconFlow 的 bge-m3，失败时降级到本地哈希向量。

降级不追求语义精度，目的是让上传 / 检索链路在外部服务抖动时依然可用，
并在日志里明确记录，便于排查。
"""

from __future__ import annotations

import asyncio
import hashlib
import logging

from langchain_openai import OpenAIEmbeddings

from app.core.config import settings
from app.utils.text import bigrams

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self) -> None:
        self._client: OpenAIEmbeddings | None = None
        self._degraded = False

    @property
    def degraded(self) -> bool:
        return self._degraded

    def _get_client(self) -> OpenAIEmbeddings:
        if self._client is None:
            self._client = OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=settings.siliconflow_api_key,
                base_url=settings.siliconflow_base_url,
                # 关键：非 OpenAI 服务不接受 token 数组，必须传原文
                check_embedding_ctx_length=False,
                chunk_size=16,
                timeout=60,
                max_retries=1,
            )
        return self._client

    def _fit(self, vector: list[float]) -> list[float]:
        dim = settings.embedding_dim
        if len(vector) == dim:
            return vector
        if len(vector) > dim:
            return vector[:dim]
        return vector + [0.0] * (dim - len(vector))

    def _hash_embedding(self, text: str) -> list[float]:
        dim = settings.embedding_dim
        vector = [0.0] * dim
        grams = bigrams(text) or {text[:32] or "empty"}
        for gram in grams:
            digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % dim
            vector[index] += 1.0 if (value >> 63) & 1 else -1.0
        norm = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / norm for v in vector]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = [(t or "").strip()[:6000] or " " for t in texts]

        for attempt in range(2):
            try:
                vectors = await self._get_client().aembed_documents(payload)
                self._degraded = False
                return [self._fit(v) for v in vectors]
            except Exception as exc:  # noqa: BLE001
                logger.warning("向量化失败(第 %s 次)：%s", attempt + 1, exc)
                await asyncio.sleep(0.8)

        self._degraded = True
        logger.error("向量服务不可用，已降级为本地哈希向量（检索精度下降）")
        return [self._hash_embedding(t) for t in payload]

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]


embedding_service = EmbeddingService()
