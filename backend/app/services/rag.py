"""RAG：文档解析 → 结构感知切分 → 向量入库 → 混合检索。

设计要点：
1. PDF 按页解析并保留页码，回答时可以把 [1] 精确指到"第 12 页"；
2. 切分使用中文优先的分隔符，避免把一句话从中间截断；
3. 检索采用「向量召回 + 字符二元组词法重排」的轻量混合策略，
   在不引入额外模型的前提下提升专有名词、公式名的命中率。
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.services.embeddings import embedding_service
from app.services.vector_store import vector_store
from app.utils.text import guess_heading, lexical_score

logger = logging.getLogger(__name__)

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".json"}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | {".pdf", ".docx"}

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=settings.chunk_size,
    chunk_overlap=settings.chunk_overlap,
    length_function=len,
    separators=["\n\n", "\n", "。", "；", "！", "？", "，", " ", ""],
    keep_separator=True,
)


def _load_pages(path: Path, suffix: str) -> list[dict[str, Any]]:
    """同步解析（放在线程池里跑），返回 [{text, page}]。"""
    suffix = suffix.lower()

    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = []
        for index, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception:  # noqa: BLE001
                text = ""
            if text.strip():
                pages.append({"text": text, "page": index})
        return pages

    if suffix == ".docx":
        from docx import Document

        document = Document(str(path))
        blocks: list[str] = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    blocks.append(" | ".join(cells))
        return [{"text": "\n".join(blocks), "page": 0}] if blocks else []

    text = path.read_text(encoding="utf-8", errors="ignore")
    return [{"text": text, "page": 0}] if text.strip() else []


def _split_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in pages:
        for piece in _splitter.split_text(page["text"]):
            content = piece.strip()
            if len(content) < 30:
                continue
            fingerprint = content[:80]
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            chunks.append(
                {
                    "content": content,
                    "page": page.get("page", 0),
                    "heading": guess_heading(content),
                }
            )
    return chunks


async def extract_text_preview(path: Path, suffix: str, limit: int = 120) -> str:
    pages = await asyncio.to_thread(_load_pages, path, suffix)
    text = " ".join(p["text"] for p in pages)
    return text.strip()[:limit]


async def process_document(document_id: int) -> None:
    """后台任务：解析 → 切分 → 向量化 → 落库。异常写入文档状态，不向外抛。"""
    async with AsyncSessionLocal() as db:
        document = await db.get(KnowledgeDocument, document_id)
        if document is None:
            return

        path = Path(settings.upload_dir) / str(document.user_id) / document.filename
        try:
            pages = await asyncio.to_thread(_load_pages, path, Path(document.filename).suffix)
            raw_chars = sum(len(p["text"]) for p in pages)
            if raw_chars < 20:
                raise ValueError("未能从文件中解析出有效文本，可能是扫描版 PDF 或空文件")

            chunks = _split_pages(pages)
            if not chunks:
                raise ValueError("文本切分后为空，请检查文件内容")

            vectors = await embedding_service.embed_documents([c["content"] for c in chunks])
            payloads = [
                {
                    "user_id": document.user_id,
                    "document_id": document.id,
                    "document_name": document.original_name,
                    "chunk_index": index,
                    "content": chunk["content"],
                    "page": chunk["page"],
                    "heading": chunk["heading"],
                }
                for index, chunk in enumerate(chunks)
            ]
            point_ids = await vector_store.upsert(
                settings.qdrant_knowledge_collection, vectors, payloads
            )

            db.add_all(
                [
                    KnowledgeChunk(
                        document_id=document.id,
                        user_id=document.user_id,
                        chunk_index=index,
                        content=chunk["content"],
                        page=chunk["page"],
                        heading=chunk["heading"],
                        qdrant_id=point_ids[index],
                    )
                    for index, chunk in enumerate(chunks)
                ]
            )
            document.status = "ready"
            document.chunk_count = len(chunks)
            document.char_count = raw_chars
            document.error = ""
            await db.commit()
            logger.info("文档 %s 入库完成，共 %s 个片段", document_id, len(chunks))

        except Exception as exc:  # noqa: BLE001
            logger.exception("文档处理失败 document_id=%s", document_id)
            document.status = "failed"
            document.error = str(exc)[:500]
            await db.commit()


async def retrieve(
    db: AsyncSession,
    user_id: int,
    query: str,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    """混合检索：Qdrant 向量召回 → 词法重排 → 去重截断。"""
    query = (query or "").strip()
    if not query:
        return []

    vector = await embedding_service.embed_query(query)
    try:
        hits = await vector_store.search(
            settings.qdrant_knowledge_collection,
            vector,
            user_id=user_id,
            limit=max(top_k * 3, 12),
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("向量检索失败：%s", exc)
        # 向量库不可用时退化为数据库关键词检索，保证不崩
        return await _fallback_keyword_search(db, user_id, query, top_k)

    scored: list[dict[str, Any]] = []
    seen: set[str] = set()
    for hit in hits:
        payload = hit["payload"]
        content = str(payload.get("content", ""))
        if not content:
            continue
        key = content[:60]
        if key in seen:
            continue
        seen.add(key)

        lexical = lexical_score(query, content)
        hybrid = 0.8 * float(hit["score"]) + 0.2 * min(1.0, lexical * 2.5)
        scored.append(
            {
                "content": content,
                "source": payload.get("document_name", "未知文档"),
                "page": int(payload.get("page", 0) or 0),
                "heading": payload.get("heading", ""),
                "document_id": payload.get("document_id"),
                "score": round(hybrid, 4),
                "vector_score": round(float(hit["score"]), 4),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


async def _fallback_keyword_search(
    db: AsyncSession, user_id: int, query: str, top_k: int
) -> list[dict[str, Any]]:
    """Qdrant 挂掉时的兜底：在 Postgres 里做 LIKE 粗筛，按词法分排序。"""
    keywords = [w for w in query.replace("？", " ").replace("，", " ").split() if len(w) >= 2]
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id).limit(200)
    if keywords:
        from sqlalchemy import or_

        stmt = stmt.where(or_(*[KnowledgeChunk.content.ilike(f"%{kw}%") for kw in keywords[:4]]))
    rows = (await db.execute(stmt)).scalars().all()

    results = [
        {
            "content": row.content,
            "source": "本地知识库",
            "page": row.page,
            "heading": row.heading,
            "document_id": row.document_id,
            "score": round(lexical_score(query, row.content), 4),
            "vector_score": 0.0,
        }
        for row in rows
    ]
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]
