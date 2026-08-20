import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LanguageBase(BaseModel):
    language: str = Field(min_length=1, max_length=100)
    proficiency: str | None = Field(default=None, max_length=50)
    reading: str | None = Field(default=None, max_length=50)
    writing: str | None = Field(default=None, max_length=50)
    speaking: str | None = Field(default=None, max_length=50)


class LanguageCreate(LanguageBase):
    pass


class LanguageUpdate(LanguageBase):
    pass


class LanguageRead(LanguageBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
