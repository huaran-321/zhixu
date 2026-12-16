from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = None


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    message_count: int
    summary: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    meta: dict = Field(default_factory=dict)
    created_at: datetime | None = None


class ConversationDetail(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]


class ConversationCreate(BaseModel):
    title: str = Field(default="新的对话", max_length=120)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
