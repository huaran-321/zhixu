from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.user import User
from app.schemas.knowledge import DocumentOut, KbStats
from app.services.embeddings import embedding_service
from app.services.rag import SUPPORTED_SUFFIXES, process_document
from app.services.vector_store import vector_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/kb", tags=["知识库"])


@router.get("/documents", response_model=list[DocumentOut])
async def list_documents(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[KnowledgeDocument]:
    rows = (
        await db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.user_id == user.id)
            .order_by(KnowledgeDocument.id.desc())
            .limit(100)
        )
    ).scalars().all()
    return list(rows)


@router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocument:
    document = await db.get(KnowledgeDocument, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=404, detail="文档不存在")
    return document


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocument:
    original_name = file.filename or "未命名文件"
    suffix = Path(original_name).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail="仅支持 PDF、Word(.docx)、Markdown、TXT、CSV 格式",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件内容为空")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413, detail=f"文件超过 {settings.max_upload_mb}MB 限制"
        )

    stored_name = f"{uuid.uuid4().hex}{suffix}"
    target_dir = Path(settings.upload_dir) / str(user.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / stored_name
    await asyncio.to_thread(target.write_bytes, content)

    document = KnowledgeDocument(
        user_id=user.id,
        filename=stored_name,
        original_name=original_name[:255],
        mime=file.content_type or "",
        size_bytes=len(content),
        status="processing",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    background.add_task(process_document, document.id)
    return document


@router.delete(
    "/documents/{document_id}", status_code=204, response_class=Response, response_model=None
)
async def delete_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    document = await db.get(KnowledgeDocument, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=404, detail="文档不存在")

    try:
        await vector_store.delete_by_document(user.id, document.id)
    except Exception:  # noqa: BLE001
        logger.warning("删除向量失败，继续删除数据库记录 document_id=%s", document.id)

    path = Path(settings.upload_dir) / str(user.id) / document.filename
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass

    await db.delete(document)
    await db.commit()


@router.get("/stats", response_model=KbStats)
async def kb_stats(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> KbStats:
    documents = await db.scalar(
        select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.user_id == user.id)
    ) or 0
    ready = await db.scalar(
        select(func.count())
        .select_from(KnowledgeDocument)
        .where(KnowledgeDocument.user_id == user.id, KnowledgeDocument.status == "ready")
    ) or 0
    chunks = await db.scalar(
        select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.user_id == user.id)
    ) or 0
    chars = await db.scalar(
        select(func.coalesce(func.sum(KnowledgeDocument.char_count), 0)).where(
            KnowledgeDocument.user_id == user.id
        )
    ) or 0

    return KbStats(
        documents=documents,
        ready_documents=ready,
        chunks=chunks,
        chars=int(chars),
        embedding_degraded=embedding_service.degraded,
    )
