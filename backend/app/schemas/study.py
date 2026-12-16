from datetime import date, datetime

from pydantic import BaseModel, Field


class TaskOut(BaseModel):
    id: int
    goal_id: int
    title: str
    detail: str = ""
    est_minutes: int = 30
    status: str = "pending"
    task_date: date


class TaskUpdate(BaseModel):
    status: str = Field(pattern="^(pending|done|skipped)$")


class GoalOut(BaseModel):
    id: int
    title: str
    description: str = ""
    target_date: date | None = None
    daily_minutes: int = 30
    status: str = "active"
    progress: float = 0.0
    done: int = 0
    total: int = 0


class QuizItemOut(BaseModel):
    id: int
    topic: str
    question: str
    options: list[str]
    difficulty: str
    knowledge_point: str | None = None
    answered: bool = False
    user_answer: str | None = None
    is_correct: bool | None = None
    answer: str | None = None
    explanation: str | None = None
    created_at: datetime | None = None


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=8)


class AnswerOut(BaseModel):
    is_correct: bool
    correct_answer: str
    explanation: str
    mastery: float
    next_review_at: date | None = None


class MistakeOut(BaseModel):
    mistake_id: int
    quiz_item_id: int
    topic: str
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    wrong_count: int
    review_count: int
    next_review_at: date
