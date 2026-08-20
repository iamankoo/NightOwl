import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OpenSourceBase(BaseModel):
    project_name: str = Field(min_length=1, max_length=255)
    organization: str | None = Field(default=None, max_length=255)
    contribution: str | None = None
    pull_requests: int | None = Field(default=None, ge=0)
    issues: int | None = Field(default=None, ge=0)
    technologies: list[str] = Field(default_factory=list)
    description: str | None = None
    url: str | None = Field(default=None, max_length=500)


class OpenSourceCreate(OpenSourceBase):
    pass


class OpenSourceUpdate(OpenSourceBase):
    pass


class OpenSourceRead(OpenSourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
