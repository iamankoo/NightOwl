"""Pydantic request/response schemas for the candidate profile API.

Kept separate from the ORM model so API responses never leak SQLAlchemy
internals and so request payloads can be validated independently of how
the data is persisted.

Education, work/internship experience, projects, and skills are NOT here -
they moved to their own independently CRUD-able resources (a candidate can
have many of each): see app/schemas/education.py, experience.py,
project.py, skill.py and their /api/education, /api/experience,
/api/projects, /api/skills endpoints (plus school_education.py,
open_source.py, research_publication.py, extracurricular.py, language.py).
This schema covers only the genuinely singular parts of a candidate
profile: personal details, address, links, preferences, availability,
compensation expectations, and career goals.
"""
import enum
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

CURRENT_YEAR = date.today().year


class RemotePreference(str, enum.Enum):
    REMOTE = "remote"
    ONSITE = "onsite"
    HYBRID = "hybrid"
    FLEXIBLE = "flexible"


class RelocationPreference(str, enum.Enum):
    YES = "yes"
    NO = "no"
    MAYBE = "maybe"


class NoticePeriodUnit(str, enum.Enum):
    DAYS = "days"
    WEEKS = "weeks"
    MONTHS = "months"


class CandidateProfileBase(BaseModel):
    # Personal
    first_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    preferred_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    date_of_birth: date | None = None
    # Voluntary/optional - never inferred anywhere in this codebase.
    gender: str | None = Field(default=None, max_length=100)
    nationality: str | None = Field(default=None, max_length=100)

    # Address / location
    location: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    permanent_address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)

    # Links
    github: str | None = Field(default=None, max_length=255)
    linkedin: str | None = Field(default=None, max_length=255)
    portfolio: str | None = Field(default=None, max_length=255)
    leetcode: str | None = Field(default=None, max_length=255)
    hackerrank: str | None = Field(default=None, max_length=255)
    kaggle: str | None = Field(default=None, max_length=255)

    # Preferences
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_preference: RemotePreference | None = None
    relocation_preference: RelocationPreference | None = None
    work_authorization: str | None = Field(default=None, max_length=255)

    # Availability
    availability: str | None = Field(default=None, max_length=255)
    earliest_joining_date: date | None = None
    notice_period: str | None = Field(default=None, max_length=100)
    preferred_duration: str | None = Field(default=None, max_length=100)
    # Structured settings feeding the deterministic availability-date
    # calculator (app/browser/date_calculator.py) - see that module for
    # how these combine with immediate_joiner/earliest_joining_date.
    notice_period_days: int | None = Field(default=None, ge=0, le=3650)
    notice_period_unit: NoticePeriodUnit | None = None
    immediate_joiner: bool | None = None
    preferred_start_time: str | None = Field(default=None, max_length=10, pattern=r"^\d{2}:\d{2}$")

    # Compensation - free text; never invented or inferred.
    expected_salary: str | None = Field(default=None, max_length=100)
    expected_stipend: str | None = Field(default=None, max_length=100)
    current_compensation: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, max_length=10)
    salary_flexible: bool | None = None

    # Career goals
    short_term_goal: str | None = None
    long_term_goal: str | None = None
    preferred_career_paths: list[str] = Field(default_factory=list)
    areas_of_interest: list[str] = Field(default_factory=list)

    @field_validator(
        "preferred_roles",
        "preferred_locations",
        "preferred_career_paths",
        "areas_of_interest",
    )
    @classmethod
    def _drop_blank_entries(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]


class CandidateProfileUpdate(CandidateProfileBase):
    """PUT payload. All fields optional; omitted fields are left unset,
    fields explicitly sent as null clear the value."""


class CandidateProfileRead(CandidateProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
