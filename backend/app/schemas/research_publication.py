import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class ResearchPublicationBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    publication_type: str | None = Field(default=None, max_length=100)
    organization: str | None = Field(default=None, max_length=255)
    role: str | None = Field(default=None, max_length=255)
    description: str | None = None
    url: str | None = Field(default=None, max_length=500)
    publication_date: date | None = None


class ResearchPublicationCreate(ResearchPublicationBase):
    pass


class ResearchPublicationUpdate(ResearchPublicationBase):
    pass


class ResearchPublicationRead(ResearchPublicationBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
