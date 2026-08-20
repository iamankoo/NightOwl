"""A single job to process: a URL the user pasted in, or a bare company
name (routed to COMPANY_DISCOVERY_REQUIRED until a later phase implements
real company/career-page discovery - see app/jobs/processor.py).

One row per item; `status` tracks it through the whole pipeline (JD
extraction -> analysis -> resume selection -> application -> submission).
`browser_session_id` lets processing resume the SAME live browser session
after a human-review/CAPTCHA/auth pause, instead of restarting from
scratch - see app/jobs/processor.py::resume_item.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Float, ForeignKey, String, Text, Uuid
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class QueueInputType(str, enum.Enum):
    URL = "url"
    COMPANY = "company"


class QueueStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    WAITING_FOR_HUMAN = "waiting_for_human"
    WAITING_FOR_CAPTCHA = "waiting_for_captcha"
    WAITING_FOR_AUTH = "waiting_for_auth"
    # Phase 6C - a distinct pause from WAITING_FOR_AUTH/CAPTCHA: the
    # application itself (not Google) is asking to check email for an
    # OTP/verification link. See app/gmail/application_verification_service.py.
    WAITING_FOR_EMAIL_VERIFICATION = "waiting_for_email_verification"
    READY_TO_APPLY = "ready_to_apply"
    APPLYING = "applying"
    READY_TO_SUBMIT = "ready_to_submit"
    SUBMITTING = "submitting"
    SUBMITTED = "submitted"
    SUBMISSION_UNCONFIRMED = "submission_unconfirmed"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    # Phase 6A explicitly does not implement company/career-page discovery
    # (see NightOwl/app/jobs/processor.py) - a bare company-name item ends
    # up here instead of ever claiming a company was "found".
    COMPANY_DISCOVERY_REQUIRED = "company_discovery_required"


# Statuses an item can still be actively worked on from - used to detect
# "this normalized URL is already in flight" duplicate submissions
# (see app/jobs/url_normalizer.py + job_queue_repository).
ACTIVE_STATUSES = frozenset(
    {
        QueueStatus.PENDING,
        QueueStatus.PROCESSING,
        QueueStatus.WAITING_FOR_HUMAN,
        QueueStatus.WAITING_FOR_CAPTCHA,
        QueueStatus.WAITING_FOR_AUTH,
        QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
        QueueStatus.READY_TO_APPLY,
        QueueStatus.APPLYING,
        QueueStatus.READY_TO_SUBMIT,
        QueueStatus.SUBMITTING,
        QueueStatus.SUBMITTED,
        QueueStatus.COMPLETED,
    }
)


class EmailVerificationStatus(str, enum.Enum):
    """Detail of a WAITING_FOR_EMAIL_VERIFICATION pause - see
    app/gmail/application_verification_service.py. Distinct from
    QueueStatus (which only needs to know "paused or not"); this is
    persisted for observability/dashboard display."""

    EMAIL_VERIFICATION_FOUND = "email_verification_found"
    EMAIL_OTP_REQUIRED = "email_otp_required"
    EMAIL_LINK_REQUIRED = "email_link_required"
    EMAIL_VERIFICATION_COMPLETED = "email_verification_completed"
    EMAIL_VERIFICATION_FAILED = "email_verification_failed"


def _enum_column(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda ec: [m.value for m in ec],
    )


class JobQueueItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_queue_items"

    # A dedicated, strictly-monotonic ordering column - NOT `created_at`.
    # MySQL's DATETIME (via TimestampMixin) has only second-level
    # precision, so items queued within the same second would otherwise
    # tie and sort non-deterministically; the UUID primary key is random
    # (not time-ordered), so it can't be used as a tiebreaker either.
    sequence: Mapped[int] = mapped_column(BigInteger, autoincrement=True, unique=True, index=True, nullable=False)

    input_type: Mapped[QueueInputType] = mapped_column(
        _enum_column(QueueInputType, "queue_input_type"), nullable=False
    )
    # Exactly what the user typed/pasted - never mutated, so the user can
    # always see what they originally asked for (see section 24/28).
    input_value: Mapped[str] = mapped_column(String(2000), nullable=False)
    # URL items only - see app/jobs/url_normalizer.py. Indexed for the
    # duplicate-detection lookup; capped at 500 (not 2000, like the other
    # URL columns here) because MySQL's index key length limit (3072
    # bytes) is exceeded by an indexed utf8mb4 VARCHAR(2000) column - the
    # same fix applied to answer_bank.normalized_question in Phase 2.
    normalized_url: Mapped[str | None] = mapped_column(String(500), nullable=True, index=True)

    status: Mapped[QueueStatus] = mapped_column(
        _enum_column(QueueStatus, "queue_status"), nullable=False, default=QueueStatus.PENDING
    )

    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    career_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # The actual apply-flow URL, discovered from the job page - distinct
    # from job_url (see app/jobs/processor.py, section 14 of the spec).
    application_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    job_description: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    # Where job_description/company/role came from: "json_ld" | "dom" |
    # "human" - purely informational/debugging.
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)

    selected_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=True
    )
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)

    # The live BrowserService session this item is (or was) attached to -
    # lets processing resume the SAME session after a pause instead of
    # reopening the job/application from scratch.
    browser_session_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    human_review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    email_verification_status: Mapped[EmailVerificationStatus | None] = mapped_column(
        _enum_column(EmailVerificationStatus, "email_verification_status"), nullable=True
    )
    # The Gmail message id last used/considered for this item's
    # verification - the safe dedup identifier (never the message body -
    # see app/gmail/application_verification_service.py).
    email_verification_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
