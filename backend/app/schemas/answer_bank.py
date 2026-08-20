import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AnswerBankCreate(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1)
    category: str | None = Field(default=None, max_length=100)
    tags: list[str] = Field(default_factory=list)


class AnswerBankUpdate(AnswerBankCreate):
    pass


class AnswerBankRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    normalized_question: str
    answer: str
    category: str | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime
