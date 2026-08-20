"""Tracks a notification sent (or attempted) for one job's processing
(Phase 6E, extended in Phase 7E). One row per (queue_item, channel,
notification_type) - the UNIQUE constraint below is the actual
duplicate-protection mechanism (see app/whatsapp/notification_service.py,
which always looks up the existing row before deciding whether to send):
a second "CAPTCHA required" or "application submitted" event for the
same queue item can never create a second SENT notification of that
type.

Keyed off JobQueueItem (queue_item_id, NOT NULL) rather than
JobApplication - a CAPTCHA can be detected before a JobApplication row
even exists (JobApplication is only created once form-filling
completes, in JobProcessor._apply - see app/models/job_application.py),
so JobQueueItem is the one anchor guaranteed to exist for every
notification type. job_application_id remains populated (nullable) for
the APPLICATION_SUBMITTED type, where a JobApplication does exist.
WhatsApp is the only channel this phase implements, but `channel` is
still a real column (not hardcoded) so a future channel doesn't require
a schema rewrite.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class NotificationChannel(str, enum.Enum):
    WHATSAPP = "whatsapp"


class NotificationType(str, enum.Enum):
    APPLICATION_SUBMITTED = "application_submitted"
    # Phase 7E - sent when a CAPTCHA/security challenge pauses an
    # application, so the user knows to come back and complete it
    # legitimately (see app/whatsapp/notification_service.py::
    # notify_captcha_required). Never sent for an application with no
    # CAPTCHA.
    CAPTCHA_REQUIRED = "captcha_required"


class NotificationStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


def _enum_column(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda ec: [m.value for m in ec],
    )


class ApplicationNotification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "application_notifications"
    __table_args__ = (
        UniqueConstraint(
            "queue_item_id", "channel", "notification_type",
            name="uq_application_notification_queue_item_channel_type",
        ),
    )

    queue_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("job_queue_items.id"), nullable=False, index=True
    )
    job_application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("job_applications.id"), nullable=True, index=True
    )
    notification_type: Mapped[NotificationType] = mapped_column(
        _enum_column(NotificationType, "notification_type"),
        nullable=False,
        default=NotificationType.APPLICATION_SUBMITTED,
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        _enum_column(NotificationChannel, "notification_channel"),
        nullable=False,
        default=NotificationChannel.WHATSAPP,
    )
    # Normalized international-format digits (no "+") - always the
    # configured WHATSAPP_NOTIFICATION_NUMBER, never candidate/recruiter/
    # job data. Masked before ever leaving the API (see
    # app/whatsapp/api_schemas.py).
    recipient: Mapped[str] = mapped_column(String(50), nullable=False)
    # The exact text that was (or would be) sent - kept for history/audit,
    # never re-derived differently on a later read.
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        _enum_column(NotificationStatus, "notification_status"),
        nullable=False,
        default=NotificationStatus.PENDING,
    )
    # Only ever set after the provider confirms the send - never guessed.
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Incremented on every send attempt (initial + each retry) - purely
    # observational, never used to cap/block retries itself (retries are
    # user-initiated, one at a time - see POST /api/whatsapp/notifications/{id}/retry).
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
