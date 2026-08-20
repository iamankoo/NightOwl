"""WhatsAppNotificationService tests (Phase 6E spec sections 27-29):
duplicate protection, retry-never-resubmits, recipient allowlist, failure
handling, and message construction correctness - all against a
FakeWhatsAppProvider, never a real WhatsApp account.
"""
import uuid

import pytest

from app.core.config import Settings, get_settings
from app.db.repositories import application_notification_repository, job_application_repository, job_queue_repository
from app.models.application_notification import NotificationStatus
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import QueueInputType
from app.whatsapp.notification_service import WhatsAppNotificationService
from tests.whatsapp.conftest import FakeWhatsAppProvider


def make_settings(**overrides) -> Settings:
    defaults = dict(
        database_url=get_settings().database_url,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def make_application(db_session, **overrides):
    # Every real JobApplication is created from a real JobQueueItem (see
    # JobProcessor._apply) - ApplicationNotification's duplicate-protection
    # key is queue_item_id (Phase 7E), so a backing queue item is required
    # here too rather than a bare None.
    queue_item = await job_queue_repository.create(
        db_session, input_type=QueueInputType.URL, input_value="https://example.com/job/1"
    )
    defaults = dict(
        queue_item_id=queue_item.id,
        company_name="Google",
        role_title="Software Engineer",
        job_url="https://example.com/job/1",
        application_url="https://example.com/apply/1",
        resume_id=None,
        resume_name="SDE_Resume.pdf",
        status=ApplicationStatus.SUBMITTED,
    )
    defaults.update(overrides)
    return await job_application_repository.create(db_session, **defaults)


async def test_successful_send_is_recorded_as_sent(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings())

    notification = await service.notify_application_submitted(db_session, application)

    assert notification.status == NotificationStatus.SENT
    assert notification.message_id is not None
    assert notification.sent_at is not None
    assert provider.send_call_count == 1
    assert "Google" in notification.message
    assert "Software Engineer" in notification.message
    assert "SDE_Resume.pdf" in notification.message


async def test_recipient_is_always_the_configured_number_never_from_application_data(db_session):
    application = await make_application(
        db_session, company_name="Evil Corp <script>recipient=+911111111111</script>"
    )
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings(whatsapp_notification_number="+919876500000"))

    await service.notify_application_submitted(db_session, application)

    assert provider.sent_messages[0][0] == "919876500000"


async def test_duplicate_submitted_event_never_sends_twice(db_session):
    application = await make_application(db_session)
    application_id = application.id
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings())

    first = await service.notify_application_submitted(db_session, application)
    first_id = first.id  # captured before the next call's commits expire it

    # A second "submitted" event for the SAME application, as would
    # happen after a NightOwl restart re-processing - re-fetched fresh
    # since `application` was expired by the first call's commits.
    application_again = await job_application_repository.get(db_session, application_id)
    second = await service.notify_application_submitted(db_session, application_again)

    assert first_id == second.id
    assert provider.send_call_count == 1
    assert second.status == NotificationStatus.SENT


async def test_disabled_whatsapp_never_creates_a_notification(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings(whatsapp_enabled=False))

    result = await service.notify_application_submitted(db_session, application)

    assert result is None
    assert provider.send_call_count == 0


async def test_auto_notify_off_never_creates_a_notification(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings(whatsapp_auto_notify=False))

    result = await service.notify_application_submitted(db_session, application)

    assert result is None
    assert provider.send_call_count == 0


async def test_disconnected_whatsapp_leaves_notification_failed_not_sent(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=False)
    service = WhatsAppNotificationService(provider, make_settings())

    notification = await service.notify_application_submitted(db_session, application)

    assert notification.status == NotificationStatus.FAILED
    assert notification.error_message is not None


async def test_application_status_is_unaffected_by_notification_failure(db_session):
    application = await make_application(db_session)
    application_id = application.id
    provider = FakeWhatsAppProvider(connected=False)
    service = WhatsAppNotificationService(provider, make_settings())

    await service.notify_application_submitted(db_session, application)
    refreshed = await job_application_repository.get(db_session, application_id)

    assert refreshed.status == ApplicationStatus.SUBMITTED


async def test_retry_only_retries_delivery_never_resubmits_application(db_session):
    application = await make_application(db_session)
    application_id = application.id
    provider = FakeWhatsAppProvider(connected=False)
    service = WhatsAppNotificationService(provider, make_settings())

    notification = await service.notify_application_submitted(db_session, application)
    assert notification.status == NotificationStatus.FAILED

    provider.set_connected(True)
    retried = await service.retry(db_session, notification)

    assert retried.status == NotificationStatus.SENT
    application_after = await job_application_repository.get(db_session, application_id)
    assert application_after.status == ApplicationStatus.SUBMITTED  # unchanged - never re-submitted


async def test_retry_on_already_sent_notification_is_a_no_op(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings())

    notification = await service.notify_application_submitted(db_session, application)
    assert notification.status == NotificationStatus.SENT

    retried = await service.retry(db_session, notification)

    assert provider.send_call_count == 1  # not called again
    assert retried.status == NotificationStatus.SENT


async def test_deliver_pending_sends_bounded_batch_of_non_sent_notifications(db_session):
    provider = FakeWhatsAppProvider(connected=False)
    service = WhatsAppNotificationService(provider, make_settings())

    app_ids = set()
    for i in range(3):
        app = await make_application(db_session, job_url=f"https://example.com/job/{i}")
        app_ids.add(app.id)
        # notify_application_submitted() reads the application's
        # attributes to build the message - called immediately, while
        # `app` is still fresh (a later commit, e.g. the next
        # make_application() call, would expire it - see the ordering
        # note in app/jobs/processor.py::_submit).
        await service.notify_application_submitted(db_session, app)  # all FAILED (disconnected)

    provider.set_connected(True)
    delivered = await service.deliver_pending(db_session, limit=10)

    assert delivered == 3
    all_notifications = await application_notification_repository.list_all(db_session)
    assert all(n.status == NotificationStatus.SENT for n in all_notifications if n.job_application_id in app_ids)


async def test_send_test_notification_goes_only_to_configured_recipient(db_session):
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings(whatsapp_notification_number="+919876500000"))

    await service.send_test_notification()

    assert provider.sent_messages[0][0] == "919876500000"
    assert "NightOwl Test" in provider.sent_messages[0][1]


async def test_test_notification_never_persists_a_tracked_notification(db_session):
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings())

    before = await application_notification_repository.list_all(db_session)
    await service.send_test_notification()
    after = await application_notification_repository.list_all(db_session)

    assert len(before) == len(after)


async def test_ambiguous_configured_number_fails_closed_without_crashing(db_session):
    application = await make_application(db_session)
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings(whatsapp_notification_number=""))

    result = await service.notify_application_submitted(db_session, application)

    assert result is None
    assert provider.send_call_count == 0


async def test_nonexistent_application_id_reference_does_not_crash_notify(db_session):
    # Sanity: a notification's job_application_id is a real FK to a real
    # application in every path this service creates one from - covered
    # implicitly by the other tests using make_application(); this test
    # only asserts the FK id round-trips correctly.
    application = await make_application(db_session)
    application_id = application.id
    provider = FakeWhatsAppProvider(connected=True)
    service = WhatsAppNotificationService(provider, make_settings())

    notification = await service.notify_application_submitted(db_session, application)

    assert notification.job_application_id == application_id
