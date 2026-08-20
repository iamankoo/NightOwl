"""Phase 7E - application checkpoints, the CAPTCHA WhatsApp notification
(#1), continuation after legitimate verification, the completion
notification (#2), and session recovery when the live browser session is
gone (backend restart / browser crash simulation) - Scenarios C, D
(session half), H, and the "six-hour absence" design from the Phase 7E
spec.
"""
from app.core.config import Settings
from app.db.repositories import application_checkpoint_repository, application_notification_repository
from app.jobs import queue_service
from app.jobs.schemas import QueueItemInput
from app.models.application_checkpoint import CheckpointType
from app.models.application_notification import NotificationChannel, NotificationStatus, NotificationType
from app.models.job_queue_item import QueueInputType, QueueStatus
from tests.jobs.conftest import make_browser_service, make_job_processor, refusing_handler
from tests.jobs.test_processor import _seed_candidate
from tests.whatsapp.conftest import FakeWhatsAppProvider
from app.whatsapp.notification_service import WhatsAppNotificationService


def _whatsapp_settings(**overrides) -> Settings:
    defaults = dict(
        database_url="mysql+asyncmy://x",
        auto_submit=False,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_captcha_detected_writes_checkpoint_and_sends_exactly_one_whatsapp_alert(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/captcha_job_posting.html")
    )
    settings = _whatsapp_settings()
    browser_service = make_browser_service(browser_manager, settings, question_handler=refusing_handler)
    provider = FakeWhatsAppProvider(connected=True)
    processor = make_job_processor(
        browser_service, settings, storage,
        whatsapp_notification_service=WhatsAppNotificationService(provider, settings),
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_CAPTCHA
    # Exactly one WhatsApp alert, and it never mentions solving/bypassing
    # anything - only that a human needs to complete legitimate verification.
    assert provider.send_call_count == 1
    sent_to, sent_text = provider.sent_messages[0]
    assert sent_to == "919876500000"
    assert "CAPTCHA" in sent_text
    assert "browser session is preserved" in sent_text.lower()

    notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.CAPTCHA_REQUIRED
    )
    assert notification is not None
    assert notification.status == NotificationStatus.SENT
    assert notification.job_application_id is None  # no JobApplication exists yet at this point

    checkpoints = await application_checkpoint_repository.list_for_queue_item(db_session, item.id)
    types = [c.checkpoint_type for c in checkpoints]
    assert CheckpointType.APPLICATION_OPENED in types
    assert CheckpointType.CAPTCHA_DETECTED in types
    # Nothing sensitive is ever recorded.
    for c in checkpoints:
        assert c.detail is None or all(
            forbidden not in (c.detail or "").lower() for forbidden in ("password", "token", "captcha image")
        )

    await browser_service.close(item.browser_session_id)


async def test_repeated_captcha_pause_never_sends_a_second_whatsapp_alert(
    db_session, browser_manager, storage, fixture_server_url
):
    """Resuming while the CAPTCHA is STILL present pauses again (existing
    Phase 5.5 re-verification behavior, unchanged) - but must never send a
    second CAPTCHA_REQUIRED notification for the same queue item."""
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/captcha_job_posting.html")
    )
    settings = _whatsapp_settings()
    browser_service = make_browser_service(browser_manager, settings, question_handler=refusing_handler)
    provider = FakeWhatsAppProvider(connected=True)
    processor = make_job_processor(
        browser_service, settings, storage,
        whatsapp_notification_service=WhatsAppNotificationService(provider, settings),
    )

    item = await processor.process_next(db_session)
    assert item.status == QueueStatus.WAITING_FOR_CAPTCHA
    assert provider.send_call_count == 1

    # The CAPTCHA is still on the page - resuming re-detects it and pauses again.
    resumed = await processor.resume_item(db_session, item.id)
    assert resumed.status == QueueStatus.WAITING_FOR_CAPTCHA
    assert provider.send_call_count == 1  # still exactly one - never spammed

    await browser_service.close(item.browser_session_id)


async def test_captcha_resolution_continues_same_session_and_sends_completion_notification(
    db_session, browser_manager, storage, fixture_server_url
):
    """Scenario C end-to-end: CAPTCHA -> checkpoint -> WhatsApp #1 ->
    simulate the human completing legitimate verification (never a fake
    bypass - the test navigates the SAME session's real page away from
    the CAPTCHA, exactly as a human's browser action would) -> resume
    detects it's gone -> continues in the SAME session -> submits ->
    WhatsApp #2. Exactly two notifications, two different types, never
    duplicated."""
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/captcha_job_posting.html")
    )
    settings = _whatsapp_settings(auto_submit=True)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=["i certify that the information provided is accurate."],
    )
    provider = FakeWhatsAppProvider(connected=True)
    processor = make_job_processor(
        browser_service, settings, storage,
        whatsapp_notification_service=WhatsAppNotificationService(provider, settings),
    )

    item = await processor.process_next(db_session)
    assert item.status == QueueStatus.WAITING_FOR_CAPTCHA
    assert provider.send_call_count == 1
    first_session_id = item.browser_session_id

    # The legitimate verification completing, from NightOwl's point of
    # view, is simply the CAPTCHA no longer being present on the SAME
    # page/session when re-checked - never simulated/faked by NightOwl
    # itself accepting a claim.
    page = browser_service.get_page(first_session_id)
    await page.goto(f"{fixture_server_url}/job_posting_embedded_form.html", wait_until="domcontentloaded")

    resumed = await processor.resume_item(db_session, item.id)

    assert resumed.browser_session_id == first_session_id  # same session throughout - never reopened
    assert resumed.status == QueueStatus.SUBMITTED

    checkpoints = await application_checkpoint_repository.list_for_queue_item(db_session, item.id)
    types = [c.checkpoint_type for c in checkpoints]
    assert CheckpointType.CAPTCHA_RESOLVED in types
    assert CheckpointType.SUBMITTED in types

    assert provider.send_call_count == 2
    second_to, second_text = provider.sent_messages[1]
    assert second_to == "919876500000"
    assert "Submitted" in second_text

    captcha_notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.CAPTCHA_REQUIRED
    )
    submitted_notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.APPLICATION_SUBMITTED
    )
    assert captcha_notification.status == NotificationStatus.SENT
    assert submitted_notification.status == NotificationStatus.SENT

    await browser_service.close(item.browser_session_id)


async def test_no_captcha_never_sends_captcha_notification(db_session, browser_manager, storage, fixture_server_url):
    """The negative case (section 16 of the spec): a normal application
    with no CAPTCHA must never trigger a CAPTCHA_REQUIRED notification."""
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = _whatsapp_settings()
    browser_service = make_browser_service(
        browser_manager, settings, allowed_consent_declarations=["i certify that the information provided is accurate."],
    )
    provider = FakeWhatsAppProvider(connected=True)
    processor = make_job_processor(
        browser_service, settings, storage,
        whatsapp_notification_service=WhatsAppNotificationService(provider, settings),
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    assert provider.send_call_count == 0
    notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.CAPTCHA_REQUIRED
    )
    assert notification is None

    await browser_service.close(item.browser_session_id)


async def test_resume_after_backend_restart_recovers_without_losing_state(
    db_session, browser_manager, storage, fixture_server_url
):
    """Simulates the "six-hour absence, backend restarted" scenario: the
    in-memory browser session is gone (as it genuinely would be after a
    process/laptop restart - NightOwl's live Playwright handles do not
    survive that), but the DB checkpoint/queue-item state is not lost.
    Resuming must recover (reopen the known URL fresh) rather than crash
    or silently restart from zero."""
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/captcha_job_posting.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings, question_handler=refusing_handler)
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)
    assert item.status == QueueStatus.WAITING_FOR_CAPTCHA
    lost_session_id = item.browser_session_id
    assert lost_session_id

    # Simulate the backend having restarted: the in-memory session store
    # no longer has this session (a fresh process would start with an
    # empty store) - NightOwl's own DB row is untouched, though.
    browser_service._sessions.pop(lost_session_id, None)  # noqa: SLF001 - test-only simulation

    recovered = await processor.resume_item(db_session, item.id)

    # Recovery reopened a NEW session (never crashed, never silently
    # claimed the old one was still alive) at the same known URL, and
    # still correctly re-detects the CAPTCHA on the freshly-reopened page.
    assert recovered.status == QueueStatus.WAITING_FOR_CAPTCHA
    assert recovered.browser_session_id != lost_session_id
    assert recovered.id == item.id  # same DB row throughout - never lost/recreated
    assert recovered.job_url == item.job_url

    checkpoints = await application_checkpoint_repository.list_for_queue_item(db_session, item.id)
    assert any(c.checkpoint_type == CheckpointType.SESSION_RECOVERED for c in checkpoints)

    await browser_service.close(recovered.browser_session_id)
