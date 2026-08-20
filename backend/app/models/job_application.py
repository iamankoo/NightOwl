"""The authoritative application-history record. One row per real
application attempt - created once a queue item's form has been filled
(reaches READY_TO_SUBMIT) and updated as submission proceeds. CSV export
(GET /api/jobs/applications/export.csv) reads from this table; it is
never the primary store itself.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ApplicationStatus(str, enum.Enum):
    READY_TO_SUBMIT = "ready_to_submit"
    SUBMITTING = "submitting"
    SUBMITTED = "submitted"
    SUBMISSION_UNCONFIRMED = "submission_unconfirmed"
    FAILED = "failed"
    COMPLETED = "completed"


class JobApplication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_applications"

    queue_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("job_queue_items.id"), nullable=True, index=True
    )

    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=True
    )
    # Denormalized snapshot of the resume's display name at application
    # time - survives the resume later being renamed or deleted from the
    # library, so history stays accurate.
    resume_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(
            ApplicationStatus,
            name="application_status",
            native_enum=False,
            values_callable=lambda ec: [m.value for m in ec],
        ),
        nullable=False,
        default=ApplicationStatus.READY_TO_SUBMIT,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
