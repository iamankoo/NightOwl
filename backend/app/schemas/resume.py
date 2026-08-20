"""Pydantic response schemas for the resume library API."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.resume import ExtractionStatus


class ResumeSummary(BaseModel):
    """Lightweight representation used in list responses - deliberately
    excludes extracted_text to keep the payload small."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    display_name: str
    file_type: str
    file_size: int
    extraction_status: ExtractionStatus
    extraction_error: str | None
    created_at: datetime
    updated_at: datetime


class ResumeDetail(ResumeSummary):
    """Full representation, including extracted text, returned for a
    single resume (upload response and GET by id)."""

    extracted_text: str | None
