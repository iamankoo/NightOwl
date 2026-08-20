"""Pydantic request/response schemas for the job queue API."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import EmailVerificationStatus, QueueInputType, QueueStatus


class QueueItemInput(BaseModel):
    type: QueueInputType
    value: str = Field(min_length=1, max_length=2000)


class QueueSubmission(BaseModel):
    items: list[QueueItemInput] = Field(min_length=1)


class QueueItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    input_type: QueueInputType
    input_value: str
    normalized_url: str | None
    status: QueueStatus
    company_name: str | None
    role_title: str | None
    job_url: str | None
    career_url: str | None
    application_url: str | None
    source: str | None
    selected_resume_id: uuid.UUID | None
    match_score: float | None
    match_reasoning: str | None
    error_message: str | None
    human_review_reason: str | None
    email_verification_status: EmailVerificationStatus | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class QueueItemDetail(QueueItemRead):
    job_description: str | None
    browser_session_id: str | None
    email_verification_message_id: str | None


class QueueSubmissionResultItem(BaseModel):
    input: QueueItemInput
    created: bool
    item: QueueItemRead | None = None
    duplicate_of: uuid.UUID | None = None
    reason: str | None = None


class QueueSubmissionResult(BaseModel):
    results: list[QueueSubmissionResultItem]


class SelectResumeRequest(BaseModel):
    resume_id: uuid.UUID


class MatchJobRequest(BaseModel):
    """Exactly one of the two must be supplied. `queue_item_id` reuses the
    already-extracted job_description stored on that queue item (no
    re-scraping); `job_description` allows ad-hoc matching (e.g. a job
    pasted straight into the /ai or /jobs dev tooling) without requiring a
    queued item at all - mirrors POST /api/ai/analyze-job's existing
    raw-text pattern."""

    queue_item_id: uuid.UUID | None = None
    job_description: str | None = Field(default=None, max_length=200_000)


class JobApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    queue_item_id: uuid.UUID | None
    company_name: str | None
    role_title: str | None
    job_url: str | None
    application_url: str | None
    resume_id: uuid.UUID | None
    resume_name: str | None
    status: ApplicationStatus
    submitted_at: datetime | None
    submission_confirmed: bool
    confirmation_text: str | None
    confirmation_url: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
