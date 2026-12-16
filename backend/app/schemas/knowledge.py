from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    mime: str
    size_bytes: int
    status: str
    error: str
    chunk_count: int
    char_count: int
    created_at: datetime | None = None


class KbStats(BaseModel):
    documents: int
    ready_documents: int
    chunks: int
    chars: int
    embedding_degraded: bool = False
