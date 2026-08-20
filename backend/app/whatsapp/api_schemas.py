"""Pydantic response schemas for /api/whatsapp/* - built from
WhatsAppStatusInfo/ApplicationNotification, never exposing session/auth
state, QR raw payloads beyond the display image, or any field a route
handler didn't explicitly choose to include (mirrors
app/gmail/api_schemas.py's safety pattern).
"""
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.application_notification import (
    ApplicationNotification,
    NotificationChannel,
    NotificationStatus,
    NotificationType,
)
from app.models.job_application import JobApplication
from app.whatsapp.phone_normalizer import mask_number
from app.whatsapp.provider import WhatsAppConnectionStatus, WhatsAppStatusInfo


class WhatsAppStatusResponse(BaseModel):
    status: WhatsAppConnectionStatus
    qr: str | None
    # Masked - see app/whatsapp/phone_normalizer.py::mask_number.
    sending_account: str | None
    notification_recipient: str | None
    error_message: str | None
    last_connected_at: datetime | None

    @classmethod
    def build(cls, info: WhatsAppStatusInfo, notification_number_masked: str | None) -> "WhatsAppStatusResponse":
        return cls(
            status=info.status,
            qr=info.qr,
            sending_account=mask_number(info.account) if info.account else None,
            notification_recipient=notification_number_masked,
            error_message=info.error_message,
            last_connected_at=info.last_connected_at,
        )


class TestNotificationResponse(BaseModel):
    sent: bool
    error_message: str | None = None


class ApplicationNotificationRead(BaseModel):
    id: uuid.UUID
    queue_item_id: uuid.UUID
    job_application_id: uuid.UUID | None
    notification_type: NotificationType
    company_name: str | None
    role_title: str | None
    application_status: str | None
    channel: NotificationChannel
    recipient: str
    status: NotificationStatus
    message_id: str | None
    error_message: str | None
    attempts: int
    sent_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def build(
        cls,
        notification: ApplicationNotification,
        application: JobApplication | None,
        queue_item_company_role: tuple[str | None, str | None] | None = None,
    ) -> "ApplicationNotificationRead":
        # Company/role come from the JobApplication when one exists
        # (APPLICATION_SUBMITTED), else fall back to the queue item's own
        # (company_name, role_title) columns (CAPTCHA_REQUIRED - no
        # JobApplication exists yet at that point). Deliberately a plain
        # (str | None, str | None) tuple, not the full JobQueueItem ORM
        # entity - see the route's own comment for why.
        queue_company, queue_role = queue_item_company_role or (None, None)
        company_name = (application.company_name if application else None) or queue_company
        role_title = (application.role_title if application else None) or queue_role
        return cls(
            id=notification.id,
            queue_item_id=notification.queue_item_id,
            job_application_id=notification.job_application_id,
            notification_type=notification.notification_type,
            company_name=company_name,
            role_title=role_title,
            application_status=application.status.value if application else None,
            channel=notification.channel,
            recipient=mask_number(notification.recipient),
            status=notification.status,
            message_id=notification.message_id,
            error_message=notification.error_message,
            attempts=notification.attempts,
            sent_at=notification.sent_at,
            created_at=notification.created_at,
            updated_at=notification.updated_at,
        )
