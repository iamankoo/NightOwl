"""Phase 7E - a durable, append-only history of the meaningful boundaries
one JobQueueItem's processing has passed through (application opened,
resume selected, form filled, CAPTCHA detected/resolved, email
verification completed, ready to submit, submitted, ...).

JobQueueItem itself already persists the CURRENT state (status,
company_name, role_title, application_url, selected_resume_id,
browser_session_id, email_verification_status, ...) - that row remains
the single source of truth for "where is this job right now" and is
NOT duplicated here. What JobQueueItem cannot represent is a *history*
of when each boundary was reached, which the "user stepped away for six
hours" scenario needs to audit/display. One row is written here at each
boundary; nothing here is ever mutated afterward.

Never stores anything sensitive: `detail` is a short, human-readable
label only - never a password, Gmail/WhatsApp token, OTP value, CAPTCHA
image/content, or raw browser profile data. See JobProcessor's
_checkpoint() call sites for what's actually recorded.
"""
import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class CheckpointType(str, enum.Enum):
    APPLICATION_OPENED = "application_opened"
    JOB_ANALYZED = "job_analyzed"
    MATCHED = "matched"
    RESUME_SELECTED = "resume_selected"
    APPLICATION_FOUND = "application_found"
    LOGIN_DETECTED = "login_detected"
    FORM_FILLING_STARTED = "form_filling_started"
    PAGE_COMPLETED = "page_completed"
    RESUME_UPLOADED = "resume_uploaded"
    EMAIL_VERIFICATION_STARTED = "email_verification_started"
    EMAIL_VERIFICATION_COMPLETED = "email_verification_completed"
    CAPTCHA_DETECTED = "captcha_detected"
    CAPTCHA_RESOLVED = "captcha_resolved"
    READY_TO_SUBMIT = "ready_to_submit"
    SUBMISSION_STARTED = "submission_started"
    SUBMITTED = "submitted"
    FAILED = "failed"
    SESSION_RECOVERED = "session_recovered"


def _enum_column(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda ec: [m.value for m in ec],
    )


class ApplicationCheckpoint(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "application_checkpoints"

    queue_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("job_queue_items.id"), nullable=False, index=True
    )
    checkpoint_type: Mapped[CheckpointType] = mapped_column(
        _enum_column(CheckpointType, "checkpoint_type"), nullable=False
    )
    # Short, human-readable, non-sensitive context - e.g. "Resume
    # selected: AI/ML Engineer Resume (score 91.5)" or "3 field(s)
    # filled". Never a password/token/OTP/CAPTCHA image - see module
    # docstring.
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
