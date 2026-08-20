import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class AchievementBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    organization: str | None = Field(default=None, max_length=255)
    description: str | None = None
    metrics: str | None = Field(default=None, max_length=500)
    achieved_date: date | None = None


class AchievementCreate(AchievementBase):
    pass


class AchievementUpdate(AchievementBase):
    pass


class AchievementRead(AchievementBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
