"""Pydantic schemas for the Phase 7B Candidate Context intelligence layer.

These are response/debug shapes only - they never back a database table
(see app/agents/services/candidate_context_service.py's module docstring
for why: the underlying Candidate Knowledge Base tables remain the only
source of truth). Kept in their own module, same pattern as every other
`app/agents/schemas/*.py` file, separate from the ORM models and from the
plain dataclass in app/agents/services/candidate_context.py.
"""
import enum
import uuid
from datetime import date

from pydantic import BaseModel


class ContextSourceType(str, enum.Enum):
    """Where a single traceable candidate-context fact came from. Mirrors
    (but is intentionally a separate enum from) AnswerSource in
    question_answer.py - AnswerSource describes how a *question* was
    answered; this describes where one *fact* inside the context came
    from, which is a finer-grained, reusable concept (e.g. one boolean
    technology answer can cite several SourceFacts of different types)."""

    CANDIDATE_PROFILE = "candidate_profile"
    EDUCATION = "education"
    EXPERIENCE = "experience"
    SKILL = "skill"
    PROJECT = "project"
    CERTIFICATION = "certification"
    ACHIEVEMENT = "achievement"
    LANGUAGE = "language"
    AVAILABILITY_RULE = "availability_rule"
    ANSWER_BANK = "answer_bank"
    RESUME = "resume"


class SourceFact(BaseModel):
    """One traceable fact, e.g. {"field": "skills", "value": "FastAPI",
    "source": "skill", "source_id": "<uuid>", "confidence": "verified"}.
    `source_id` is the entity's own Candidate Knowledge Base row id - safe
    to log/debug locally, but never sent to a job application website."""

    field: str
    value: str
    source: ContextSourceType
    source_id: str | None = None
    confidence: str = "verified"


class ConflictRecord(BaseModel):
    """A field where two trusted sources disagree - never silently
    resolved by discarding one value. `resolved_value`/`resolution` are
    populated only when the existing source-priority order can explain a
    deterministic resolution (e.g. structured profile data always outranks
    resume text); the conflict itself is still always reported."""

    field: str
    source_a: str
    value_a: str
    source_b: str
    value_b: str
    reason: str
    resolved_value: str | None = None
    resolution: str | None = None


class AvailabilitySummaryItem(BaseModel):
    """One evaluated CandidateAvailabilityService result - never a second
    availability engine, just a serializable view of what that service
    already computed."""

    opportunity_type: str
    work_mode: str
    available: bool
    availability_date: date | None
    reason: str
    human_review_required: bool
    source: str


class ResumeSummaryItem(BaseModel):
    id: uuid.UUID
    original_filename: str
    display_name: str
    role_focus: list[str]
    extraction_status: str


class CandidateContextDebugView(BaseModel):
    """A safe, read-only development/debug snapshot of the assembled
    Candidate Context (Phase 7B section 21). Deliberately excludes raw
    resume text, DOB, address, phone, email, salary, work authorization,
    and every credential/token table (Gmail/WhatsApp/ChatGPT session data
    live in entirely separate models never touched here)."""

    has_data: bool
    name: str | None
    preferred_roles: list[str]
    preferred_locations: list[str]
    employment_types: list[str]
    accepted_work_modes: list[str]
    education_count: int
    experience_count: int
    skills_count: int
    projects_count: int
    certifications_count: int
    achievements_count: int
    languages_count: int
    resumes: list[ResumeSummaryItem]
    availability: list[AvailabilitySummaryItem]
    conflicts: list[ConflictRecord]
