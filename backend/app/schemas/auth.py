from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=72)
    nickname: str = Field(default="", max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("邮箱格式不正确")
        return value


class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nickname: str
    created_at: datetime | None = None


class ProfileOut(BaseModel):
    level: str = "未评估"
    summary: str = ""
    facts: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)


class MeOut(BaseModel):
    user: UserOut
    profile: ProfileOut


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserUpdate(BaseModel):
    nickname: str | None = Field(default=None, max_length=32)
    level: str | None = Field(default=None, max_length=32)
    preferences: dict | None = None
