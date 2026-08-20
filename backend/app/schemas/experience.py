import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.experience import ExperienceType


class ExperienceBase(BaseModel):
    experience_type: ExperienceType = ExperienceType.FULL_TIME
    company: str = Field(min_length=1, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    description: str | None = None


class ExperienceCreate(ExperienceBase):
    pass


class ExperienceUpdate(ExperienceBase):
    pass


class ExperienceRead(ExperienceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
