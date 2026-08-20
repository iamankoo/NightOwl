"""WhatsAppNotificationService - the ONLY place that decides whether/what
to send for a confirmed application or a CAPTCHA pause, constructs the
message, and records the result (Phase 6E spec section 21, extended in
Phase 7E for CAPTCHA). JobProcessor only calls notify_application_submitted()
with the already-confirmed JobApplication, or notify_captcha_required()
with the paused JobQueueItem; it never constructs WhatsApp message text
itself and never talks to WhatsAppProvider directly.

Recipient allowlist (spec section 4): the ONLY recipient this service
ever uses is `settings.whatsapp_notification_number`, normalized via
app/whatsapp/phone_normalizer.py. No method on this class accepts a
recipient parameter from a caller - there is structurally no code path by
which job/company/recruiter data could change who gets notified.

Duplicate protection (spec section 16, extended in Phase 7E): keyed on
(queue_item_id, channel, notification_type) via ApplicationNotification's
unique constraint - both notify_* methods always look up the existing row
first and never re-send once a row is SENT for that (queue item, type)
pair, including across a NightOwl restart. Exactly one CAPTCHA_REQUIRED
notification and one APPLICATION_SUBMITTED notification can ever exist
per queue item.
"""
import logging
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.repositories import application_notification_repository
from app.models.application_notification import (
    ApplicationNotification,
    NotificationChannel,
    NotificationStatus,
    NotificationType,
)
from app.models.job_application import JobApplication
from app.whatsapp.exceptions import WhatsAppConfigurationError, WhatsAppError
from app.whatsapp.message_renderer import (
    render_application_submitted_message,
    render_captcha_required_message,
    render_test_message,
)
from app.whatsapp.phone_normalizer import normalize_number
from app.whatsapp.provider import WhatsAppProvider

logger = logging.getLogger("nightowl.whatsapp")

# A bounded batch, never an unlimited backlog resend (Phase 6E spec
# section 20) - additional older pending notifications simply wait for
# the next reconnect/delivery pass or an explicit manual retry.
MAX_PENDING_DELIVERY_BATCH = 10


class WhatsAppNotificationService:
    def __init__(self, provider: WhatsAppProvider, settings: Settings):
        self._provider = provider
        self._settings = settings

    def _recipient(self) -> str:
        # The single source of truth for "who gets notified" - see the
        # module docstring's recipient-allowlist note.
        return normalize_number(self._settings.whatsapp_notification_number, self._settings.whatsapp_default_country_code)

    async def notify_application_submitted(
        self,
        db: AsyncSession,
        application: JobApplication,
        opportunity_type: str | None = None,
        location: str | None = None,
    ) -> ApplicationNotification | None:
        if not self._settings.whatsapp_enabled or not self._settings.whatsapp_auto_notify:
            return None
        if application.queue_item_id is None:
            # Defensive - every real JobApplication is created from a
            # queue item (see JobProcessor._apply). Without one, there is
            # no valid anchor for the duplicate-protection key.
            logger.warning("whatsapp.notification.missing_queue_item_id", extra={"job_application_id": str(application.id)})
            return None

        existing = await application_notification_repository.get_by_queue_item(
            db, application.queue_item_id, NotificationChannel.WHATSAPP, NotificationType.APPLICATION_SUBMITTED
        )
        if existing is not None and existing.status == NotificationStatus.SENT:
            # Already delivered for this application - never resend, even
            # after a NightOwl restart or a duplicate submitted event.
            return existing

        try:
            recipient = self._recipient()
        except WhatsAppConfigurationError as exc:
            logger.error("whatsapp.notification.configuration_error", extra={"error": str(exc)})
            return None

        message = render_application_submitted_message(
            company=application.company_name or "Not recorded",
            role=application.role_title or "Not recorded",
            resume_name=application.resume_name,
            status_label=application.status.value.replace("_", " ").title(),
            submitted_at=application.submitted_at or datetime.utcnow(),
            location=location,
            opportunity_type=opportunity_type,
            application_url=application.application_url,
        )

        if existing is None:
            existing = await application_notification_repository.create(
                db,
                queue_item_id=application.queue_item_id,
                job_application_id=application.id,
                notification_type=NotificationType.APPLICATION_SUBMITTED,
                channel=NotificationChannel.WHATSAPP,
                recipient=recipient,
                message=message,
                status=NotificationStatus.PENDING,
            )
        else:
            # A prior FAILED attempt for this application - update the
            # message in case application data changed, then retry.
            existing = await application_notification_repository.save(
                db, existing, job_application_id=application.id, recipient=recipient, message=message
            )

        return await self._attempt_send(db, existing)

    async def notify_captcha_required(
        self,
        db: AsyncSession,
        queue_item_id: uuid.UUID,
        company_name: str | None,
        role_title: str | None,
        application_url: str | None,
    ) -> ApplicationNotification | None:
        """Sent once when a CAPTCHA/security challenge pauses a job
        (Phase 7E). Never sent for a job with no CAPTCHA. Duplicate-safe
        exactly like notify_application_submitted - a second CAPTCHA
        pause for the SAME queue item (e.g. the user resumes, it detects
        CAPTCHA again) never sends a second notification.

        Deliberately takes plain values (not the JobQueueItem ORM entity)
        - the caller (JobProcessor._pause) has typically just committed a
        save() on that exact row moments earlier, and passing the live
        object risks an implicit identity-map refresh mid-flight that can
        trip a MissingGreenlet error in this SQLAlchemy/asyncmy
        combination (the same reasoning as _notify_application_submitted's
        docstring below, applied one level earlier)."""
        if not self._settings.whatsapp_enabled or not self._settings.whatsapp_auto_notify:
            return None

        existing = await application_notification_repository.get_by_queue_item(
            db, queue_item_id, NotificationChannel.WHATSAPP, NotificationType.CAPTCHA_REQUIRED
        )
        if existing is not None and existing.status == NotificationStatus.SENT:
            return existing

        try:
            recipient = self._recipient()
        except WhatsAppConfigurationError as exc:
            logger.error("whatsapp.notification.configuration_error", extra={"error": str(exc)})
            return None

        message = render_captcha_required_message(
            company=company_name,
            role=role_title,
            application_url=application_url,
        )

        if existing is None:
            existing = await application_notification_repository.create(
                db,
                queue_item_id=queue_item_id,
                job_application_id=None,
                notification_type=NotificationType.CAPTCHA_REQUIRED,
                channel=NotificationChannel.WHATSAPP,
                recipient=recipient,
                message=message,
                status=NotificationStatus.PENDING,
            )
        else:
            existing = await application_notification_repository.save(
                db, existing, recipient=recipient, message=message
            )

        return await self._attempt_send(db, existing)

    async def retry(self, db: AsyncSession, notification: ApplicationNotification) -> ApplicationNotification:
        """Retries DELIVERY only - never re-submits the underlying job
        application (Phase 6E spec section 18's critical distinction)."""
        if notification.status == NotificationStatus.SENT:
            return notification
        return await self._attempt_send(db, notification)

    async def deliver_pending(self, db: AsyncSession, limit: int = MAX_PENDING_DELIVERY_BATCH) -> int:
        """Attempts delivery for up to `limit` non-SENT notifications,
        oldest first - called after a successful reconnect (spec section
        20). Returns how many were successfully delivered.

        Collects just the ids to process up front, then re-fetches and
        sends ONE notification at a time - each _attempt_send() commit
        expires every other already-loaded row's attributes (SQLAlchemy's
        default expire_on_commit), so a batch loaded once and iterated
        directly would fail past the first send. See the ordering note in
        app/jobs/processor.py::_submit for the same rule applied there.
        """
        if not self._settings.whatsapp_enabled:
            return 0
        all_notifications = await application_notification_repository.list_all(db)
        pending = sorted(
            (
                (n.id, n.created_at)
                for n in all_notifications
                if n.status != NotificationStatus.SENT
            ),
            key=lambda pair: pair[1],
        )
        pending_ids = [notification_id for notification_id, _ in pending]
        delivered = 0
        for notification_id in pending_ids[:limit]:
            notification = await application_notification_repository.get(db, notification_id)
            if notification is None or notification.status == NotificationStatus.SENT:
                continue
            result = await self._attempt_send(db, notification)
            if result.status == NotificationStatus.SENT:
                delivered += 1
        return delivered

    async def send_test_notification(self) -> None:
        """Stateless - never tracked in application_notifications (there
        is no JobApplication to key it to), and ALWAYS goes only to the
        configured recipient. Raises WhatsAppError on failure; the caller
        (the API route) reports that directly rather than silently
        swallowing it."""
        recipient = self._recipient()
        await self._provider.send_message(recipient, render_test_message())

    async def _attempt_send(
        self, db: AsyncSession, notification: ApplicationNotification
    ) -> ApplicationNotification:
        notification = await application_notification_repository.save(
            db, notification, attempts=notification.attempts + 1
        )
        try:
            result = await self._provider.send_message(notification.recipient, notification.message)
        except WhatsAppError as exc:
            logger.warning("whatsapp.notification.send_failed", extra={"error": str(exc)})
            return await application_notification_repository.save(
                db, notification, status=NotificationStatus.FAILED, error_message=str(exc)
            )

        return await application_notification_repository.save(
            db,
            notification,
            status=NotificationStatus.SENT,
            message_id=result.message_id,
            sent_at=datetime.utcnow(),
            error_message=None,
        )
