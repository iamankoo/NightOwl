"""A single cold-email / recruiter-outreach draft or send (Phase 6D). One
row per outreach attempt - created as DRAFT by OutreachComposer, updated in
place as it moves toward SENT (or FAILED/CANCELLED). Never marked SENT
except after GmailProvider.send_message confirms the send - see
app/outreach/send_service.py.

Distinct from JobApplication (app/models/job_application.py): a
JobApplication is a record of actually applying to a job through the
browser-automation pipeline; an OutreachEmail is a cold email/recruiter
message, which may or may not be linked to a JobQueueItem (see
queue_item_id) and never itself represents "applied".
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.candidate_availability_rule import OpportunityType, WorkMode, enum_column
from app.models.email_template import OutreachType


class OutreachEmailStatus(str, enum.Enum):
    DRAFT = "draft"
    READY = "ready"
    AWAITING_APPROVAL = "awaiting_approval"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


class OutreachEmail(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "outreach_emails"

    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    # Never fabricated - see app/outreach/template_variables.py. NULL when
    # the user did not supply a recruiter name; the template renders a
    # safe generic greeting instead (never an invented name).
    recipient_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # Set only for job-linked outreach (section 25) - NULL for
    # company-only outreach (section 26).
    queue_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("job_queue_items.id"), nullable=True, index=True
    )

    opportunity_type: Mapped[OpportunityType] = mapped_column(
        enum_column(OpportunityType, "outreach_opportunity_type"), nullable=False
    )
    work_mode: Mapped[WorkMode] = mapped_column(
        enum_column(WorkMode, "outreach_work_mode"), nullable=False, default=WorkMode.UNSPECIFIED
    )
    outreach_type: Mapped[OutreachType] = mapped_column(
        enum_column(OutreachType, "outreach_email_outreach_type"), nullable=False
    )

    template_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("email_templates.id"), nullable=True
    )
    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=True
    )
    attach_resume: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Structured availability sentence actually used in this email (see
    # AvailabilityMessageGenerator) - stored so history/audit never has to
    # recompute what was said at send time.
    availability_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_personalization_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[OutreachEmailStatus] = mapped_column(
        enum_column(OutreachEmailStatus, "outreach_email_status"),
        nullable=False,
        default=OutreachEmailStatus.DRAFT,
    )
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Only ever set after GmailProvider.send_message returns successfully
    # - never guessed/faked. Thread id lets a later phase implement
    # follow-up-in-thread without re-deriving it (section 19).
    gmail_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
