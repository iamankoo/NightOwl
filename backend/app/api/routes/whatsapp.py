"""WhatsApp notification HTTP routes - all connection/notification logic
lives in WhatsAppConnectionService/WhatsAppNotificationService, never
here. No route ever accepts a recipient parameter (Phase 6E spec section
10: "Do not allow arbitrary recipient input in the frontend") - the
recipient is always read from server-side configuration.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_whatsapp_connection_service, get_whatsapp_notification_service
from app.core.config import Settings, get_settings
from app.db.repositories import application_notification_repository, job_application_repository
from app.db.session import get_db
from app.whatsapp.api_schemas import ApplicationNotificationRead, TestNotificationResponse, WhatsAppStatusResponse
from app.whatsapp.connection_service import WhatsAppConnectionService
from app.whatsapp.exceptions import WhatsAppConfigurationError, WhatsAppError
from app.whatsapp.notification_service import WhatsAppNotificationService
from app.whatsapp.phone_normalizer import mask_number, normalize_number

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


def _masked_recipient(settings: Settings) -> str | None:
    try:
        return mask_number(normalize_number(settings.whatsapp_notification_number, settings.whatsapp_default_country_code))
    except WhatsAppConfigurationError:
        return None


@router.get("/status", response_model=WhatsAppStatusResponse)
async def whatsapp_status(
    service: WhatsAppConnectionService = Depends(get_whatsapp_connection_service),
    settings: Settings = Depends(get_settings),
) -> WhatsAppStatusResponse:
    info = await service.status()
    return WhatsAppStatusResponse.build(info, _masked_recipient(settings))


@router.post("/connect", response_model=WhatsAppStatusResponse)
async def whatsapp_connect(
    db: AsyncSession = Depends(get_db),
    service: WhatsAppConnectionService = Depends(get_whatsapp_connection_service),
    notification_service: WhatsAppNotificationService = Depends(get_whatsapp_notification_service),
    settings: Settings = Depends(get_settings),
) -> WhatsAppStatusResponse:
    if not settings.whatsapp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WhatsApp notifications are disabled - set WHATSAPP_ENABLED=true in .env to enable them.",
        )
    info = await service.connect()
    if info.status.value == "connected":
        # Bounded delivery of anything that was PENDING/FAILED while
        # disconnected (Phase 6E spec section 20) - never an unlimited
        # backlog resend.
        await notification_service.deliver_pending(db)
    return WhatsAppStatusResponse.build(info, _masked_recipient(settings))


@router.post("/disconnect", response_model=WhatsAppStatusResponse)
async def whatsapp_disconnect(
    service: WhatsAppConnectionService = Depends(get_whatsapp_connection_service),
    settings: Settings = Depends(get_settings),
) -> WhatsAppStatusResponse:
    info = await service.disconnect()
    return WhatsAppStatusResponse.build(info, _masked_recipient(settings))


@router.post("/test", response_model=TestNotificationResponse)
async def whatsapp_test(
    notification_service: WhatsAppNotificationService = Depends(get_whatsapp_notification_service),
    settings: Settings = Depends(get_settings),
) -> TestNotificationResponse:
    if not settings.whatsapp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WhatsApp notifications are disabled - set WHATSAPP_ENABLED=true in .env to enable them.",
        )
    try:
        await notification_service.send_test_notification()
    except WhatsAppError as exc:
        return TestNotificationResponse(sent=False, error_message=str(exc))
    return TestNotificationResponse(sent=True)


async def _queue_item_company_role(db: AsyncSession, queue_item_id: uuid.UUID | None) -> tuple[str | None, str | None] | None:
    """Deliberately a raw textual query, not an ORM select() against
    JobQueueItem - a queue item referenced here has typically just been
    created/mutated earlier in the same request/session, and any ORM
    query touching that entity (even a column-only select()) can trigger
    an implicit identity-map refresh of the now-expired instance that
    isn't correctly greenlet-wrapped in this SQLAlchemy/asyncmy
    combination (a MissingGreenlet error). A raw SQL text() query never
    touches the ORM identity map at all, sidestepping that class of bug
    entirely - safe here since this returns two plain display strings,
    never used to construct/track an ORM entity."""
    if queue_item_id is None:
        return None
    result = await db.execute(
        text("SELECT company_name, role_title FROM job_queue_items WHERE id = :id"),
        {"id": queue_item_id.hex},
    )
    row = result.first()
    return (row[0], row[1]) if row else None


@router.get("/notifications", response_model=list[ApplicationNotificationRead])
async def list_notifications(db: AsyncSession = Depends(get_db)) -> list[ApplicationNotificationRead]:
    notifications = await application_notification_repository.list_all(db)
    results = []
    for notification in notifications:
        job_application_id = notification.job_application_id
        application = await job_application_repository.get(db, job_application_id) if job_application_id else None
        queue_item_company_role = await _queue_item_company_role(db, notification.queue_item_id)
        results.append(ApplicationNotificationRead.build(notification, application, queue_item_company_role))
    return results


@router.post("/notifications/{notification_id}/retry", response_model=ApplicationNotificationRead)
async def retry_notification(
    notification_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    notification_service: WhatsAppNotificationService = Depends(get_whatsapp_notification_service),
) -> ApplicationNotificationRead:
    notification = await application_notification_repository.get(db, notification_id)
    if notification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    notification = await notification_service.retry(db, notification)
    job_application_id = notification.job_application_id
    application = await job_application_repository.get(db, job_application_id) if job_application_id else None
    queue_item_company_role = await _queue_item_company_role(db, notification.queue_item_id)
    return ApplicationNotificationRead.build(notification, application, queue_item_company_role)
