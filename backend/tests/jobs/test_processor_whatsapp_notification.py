"""JobProcessor + WhatsAppNotificationService integration (Phase 6E spec
sections 28/41-44): the confirmed-submission branch fires exactly one
WhatsApp notification, application success is never affected by a
WhatsApp failure, and a non-notified pipeline (auto_submit disabled,
service not configured) never touches WhatsApp at all.

Same real-fixture-page/real-Chromium pattern as tests/jobs/test_processor.py
- read that file and tests/jobs/conftest.py first. Never a real WhatsApp
account - always tests/whatsapp/conftest.py::FakeWhatsAppProvider.
"""
from app.core.config import Settings, get_settings
from app.db.repositories import application_notification_repository, job_application_repository
from app.jobs import queue_service
from app.jobs.schemas import QueueItemInput
from app.models.application_notification import NotificationChannel, NotificationStatus, NotificationType
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import QueueInputType, QueueStatus
from app.whatsapp.notification_service import WhatsAppNotificationService
from tests.jobs.conftest import make_browser_service, make_job_processor, refusing_handler
from tests.jobs.test_processor import ALLOWED_CERTIFY_DECLARATION, _seed_candidate
from tests.whatsapp.conftest import FakeWhatsAppProvider


def make_whatsapp_settings(**overrides) -> Settings:
    defaults = dict(
        database_url=get_settings().database_url,
        auto_submit=True,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_confirmed_submission_sends_exactly_one_whatsapp_notification(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = make_whatsapp_settings()
    provider = FakeWhatsAppProvider(connected=True)
    notification_service = WhatsAppNotificationService(provider, settings)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(
        browser_service, settings, storage, whatsapp_notification_service=notification_service
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.SUBMITTED
    assert provider.send_call_count == 1
    sent_to, sent_text = provider.sent_messages[0]
    assert sent_to == "919876500000"
    assert "Gamma Software" in sent_text
    assert "Frontend Engineer" in sent_text

    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.APPLICATION_SUBMITTED
    )
    assert notification is not None
    assert notification.status == NotificationStatus.SENT

    await browser_service.close(item.browser_session_id)


async def test_auto_submit_disabled_never_touches_whatsapp(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = make_whatsapp_settings(auto_submit=False)
    provider = FakeWhatsAppProvider(connected=True)
    notification_service = WhatsAppNotificationService(provider, settings)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(
        browser_service, settings, storage, whatsapp_notification_service=notification_service
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    assert provider.send_call_count == 0
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    all_notifications = await application_notification_repository.list_all(db_session)
    assert not any(n.job_application_id == application.id for n in all_notifications)

    await browser_service.close(item.browser_session_id)


async def test_disconnected_whatsapp_does_not_affect_application_success(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = make_whatsapp_settings()
    provider = FakeWhatsAppProvider(connected=False)  # disconnected
    notification_service = WhatsAppNotificationService(provider, settings)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(
        browser_service, settings, storage, whatsapp_notification_service=notification_service
    )

    item = await processor.process_next(db_session)

    # Application success is completely unaffected (Phase 6E spec section 44).
    assert item.status == QueueStatus.SUBMITTED
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    assert application.submission_confirmed is True

    notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.APPLICATION_SUBMITTED
    )
    assert notification is not None
    assert notification.status == NotificationStatus.FAILED

    await browser_service.close(item.browser_session_id)


async def test_whatsapp_service_not_configured_leaves_submission_unaffected(
    db_session, browser_manager, storage, fixture_server_url
):
    """The default/disabled contract: make_job_processor's
    whatsapp_notification_service=None default (matching every
    pre-Phase-6E caller of make_job_processor) means the pipeline never
    touches WhatsApp at all."""
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = Settings(database_url=get_settings().database_url, auto_submit=True)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(browser_service, settings, storage)  # no whatsapp service

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.SUBMITTED
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    all_notifications = await application_notification_repository.list_all(db_session)
    assert not any(n.job_application_id == application.id for n in all_notifications)

    await browser_service.close(item.browser_session_id)


async def test_arbitrary_notification_exception_never_fails_an_already_successful_submission(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = make_whatsapp_settings()
    provider = FakeWhatsAppProvider(connected=True)
    provider.next_send_error = RuntimeError("boom - unexpected provider crash, not a normal WhatsAppError")
    notification_service = WhatsAppNotificationService(provider, settings)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(
        browser_service, settings, storage, whatsapp_notification_service=notification_service
    )

    item = await processor.process_next(db_session)

    # The submission itself must still succeed even though the
    # notification pathway raised an exception the service doesn't
    # normally handle (RuntimeError, not WhatsAppError) - JobProcessor's
    # broad except Exception around the notification call must swallow it.
    assert item.status == QueueStatus.SUBMITTED
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    assert application.submission_confirmed is True

    await browser_service.close(item.browser_session_id)
