import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExtracurricularBase(BaseModel):
    organization: str = Field(min_length=1, max_length=255)
    role: str | None = Field(default=None, max_length=255)
    activity: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    responsibilities: str | None = None
    achievements: str | None = None


class ExtracurricularCreate(ExtracurricularBase):
    pass


class ExtracurricularUpdate(ExtracurricularBase):
    pass


class ExtracurricularRead(ExtracurricularBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
