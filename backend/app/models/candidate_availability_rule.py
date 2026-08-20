"""Structured candidate availability, per opportunity type and work mode
(Phase 6D). Extends - never duplicates - the existing Phase 5.5
availability fields on CandidateProfile (notice_period_days,
notice_period_unit, immediate_joiner, earliest_joining_date), which
remain the single-value fallback when no rule exists for a given
(opportunity_type, work_mode) combination. See
app/outreach/availability_service.py::CandidateAvailabilityService - the
ONLY place that reads/interprets these rows; never duplicated in email
templates, JobProcessor, QuestionAnswerer, or the frontend.

OpportunityType/WorkMode are defined here (not a second time elsewhere)
and reused by EmailTemplate and OutreachEmail.
"""
import enum
from datetime import date

from sqlalchemy import Boolean, Date, Enum, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class OpportunityType(str, enum.Enum):
    INTERNSHIP = "internship"
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    RESEARCH = "research"
    OTHER = "other"


class WorkMode(str, enum.Enum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ON_SITE = "on_site"
    UNSPECIFIED = "unspecified"


def enum_column(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda ec: [m.value for m in ec],
    )


class CandidateAvailabilityRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidate_availability_rules"

    opportunity_type: Mapped[OpportunityType] = mapped_column(
        enum_column(OpportunityType, "availability_opportunity_type"), nullable=False
    )
    # NULL = applies to any work mode for this opportunity_type (a
    # catch-all rule). A row with an EXACT work_mode always takes
    # priority over one with work_mode=NULL for the same opportunity
    # type - see CandidateAvailabilityService.is_available. Never
    # inferred/guessed from unrelated profile fields.
    work_mode: Mapped[WorkMode | None] = mapped_column(
        enum_column(WorkMode, "availability_work_mode"), nullable=True
    )
    available_immediately: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Required when available_immediately is False. This is the ONLY
    # place a concrete availability date lives - it is candidate DATA,
    # never a hardcoded value in application code or a template string.
    available_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
