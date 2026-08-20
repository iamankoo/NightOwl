"""Persistent, user-editable outreach email templates (Phase 6D).

A template is pure structure + placeholder text - it must never contain a
hardcoded candidate fact (name, skills, availability, etc.); those are
substituted at render time from app/outreach/template_variables.py. See
app/outreach/template_renderer.py for the substitution engine (data-only,
never executes template content as code) and
app/outreach/template_selector.py::OutreachTemplateSelector for how one of
several matching templates is chosen for a given draft.

opportunity_type/work_mode are nullable here specifically to express a
"wildcard" template that applies across opportunity types or work modes
(e.g. a REFERRAL_REQUEST template that reads the same for an internship or
a full-time role) - NULL is a deliberate modeling choice, not a data-entry
gap.
"""
import enum

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.candidate_availability_rule import OpportunityType, WorkMode, enum_column


class OutreachType(str, enum.Enum):
    RECRUITER_OUTREACH = "recruiter_outreach"
    HIRING_MANAGER_OUTREACH = "hiring_manager_outreach"
    REFERRAL_REQUEST = "referral_request"
    JOB_APPLICATION = "job_application"
    FOLLOW_UP = "follow_up"
    GENERAL_INTRODUCTION = "general_introduction"


class EmailTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "email_templates"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # NULL = applies to any opportunity type / work mode (a wildcard) -
    # see OutreachTemplateSelector for how an exact match is preferred
    # over a wildcard.
    opportunity_type: Mapped[OpportunityType | None] = mapped_column(
        enum_column(OpportunityType, "template_opportunity_type"), nullable=True
    )
    outreach_type: Mapped[OutreachType] = mapped_column(
        enum_column(OutreachType, "outreach_type"), nullable=False
    )
    work_mode: Mapped[WorkMode | None] = mapped_column(
        enum_column(WorkMode, "template_work_mode"), nullable=True
    )

    # {{namespace.field}} placeholders only - see
    # app/outreach/template_renderer.py. Never interpreted as code.
    subject_template: Mapped[str] = mapped_column(String(500), nullable=False)
    body_template: Mapped[str] = mapped_column(Text, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # The fallback template for its outreach_type when nothing more
    # specific matches - see OutreachTemplateSelector priority 5. At most
    # one default template should be active per outreach_type, but this is
    # a service-level convention, not a DB constraint (mirrors
    # CandidateProfile's singleton-by-convention pattern).
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
