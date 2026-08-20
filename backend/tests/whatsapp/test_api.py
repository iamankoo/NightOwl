"""HTTP-level tests for /api/whatsapp/* (Phase 6E spec sections 23/30/42).
Uses the real route -> WhatsAppConnectionService/WhatsAppNotificationService
dependency chain via the `client`/`db_session` fixtures (tests/conftest.py),
with app.dependency_overrides[get_whatsapp_provider] injecting
FakeWhatsAppProvider so nothing here ever talks to a real local
whatsapp-service process or a real WhatsApp account.
"""
from app.api.deps import get_whatsapp_connection_service, get_whatsapp_notification_service, get_whatsapp_provider
from app.core.config import Settings, get_settings
from app.db.repositories import application_notification_repository, job_application_repository, job_queue_repository
from app.main import app
from app.models.application_notification import NotificationChannel, NotificationStatus
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import QueueInputType
from app.whatsapp.connection_service import WhatsAppConnectionService
from app.whatsapp.notification_service import WhatsAppNotificationService
from tests.whatsapp.conftest import FakeWhatsAppProvider


async def _make_queue_item(db_session, url: str):
    queue_item = await job_queue_repository.create(db_session, input_type=QueueInputType.URL, input_value=url)
    # Expunged (not just read) immediately - only .id is needed from here.
    # Leaving this instance in the session's identity map causes a later,
    # unrelated db.execute() call (e.g. inside the HTTP route this test
    # calls next) to implicitly refresh this now-expired instance during
    # autoflush - and that implicit refresh trips a MissingGreenlet error
    # in this SQLAlchemy/asyncmy combination. Expunging stops SQLAlchemy
    # from tracking/refreshing it at all; the committed DB row is
    # unaffected.
    db_session.expunge(queue_item)
    return queue_item


def enabled_settings(**overrides) -> Settings:
    defaults = dict(
        database_url=get_settings().database_url,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _override(provider, settings=None):
    # get_whatsapp_connection_service/get_whatsapp_notification_service
    # call get_settings() as a bare (non-Depends()) call internally - the
    # same established pattern as get_gmail_connection_service et al (see
    # app/api/deps.py) - so overriding app.dependency_overrides[get_settings]
    # alone reaches only the ROUTE's own `settings: Settings = Depends(...)`
    # parameter, not the service objects. Override the service-producing
    # dependencies directly (built with the SAME settings) so both layers
    # agree on whatsapp_enabled/whatsapp_notification_number for the test.
    settings = settings or enabled_settings()
    app.dependency_overrides[get_whatsapp_provider] = lambda: provider
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_whatsapp_connection_service] = lambda: WhatsAppConnectionService(
        provider, settings
    )
    app.dependency_overrides[get_whatsapp_notification_service] = lambda: WhatsAppNotificationService(
        provider, settings
    )


async def test_status_reports_disabled_when_whatsapp_not_enabled(client):
    _override(FakeWhatsAppProvider(connected=True), enabled_settings(whatsapp_enabled=False))

    response = await client.get("/api/whatsapp/status")

    assert response.status_code == 200
    assert response.json()["status"] == "disabled"


async def test_status_reports_connected_with_masked_account_and_recipient(client):
    _override(FakeWhatsAppProvider(connected=True), enabled_settings())

    response = await client.get("/api/whatsapp/status")
    body = response.json()

    assert body["status"] == "connected"
    assert body["sending_account"] is not None
    assert "919876500000" not in body["sending_account"]
    assert body["notification_recipient"] is not None
    assert "919876500000" not in body["notification_recipient"]
    assert body["notification_recipient"].startswith("+91")


async def test_full_configured_number_never_appears_verbatim_in_any_status_response(client):
    _override(FakeWhatsAppProvider(connected=True, account="919876500000"), enabled_settings())

    response = await client.get("/api/whatsapp/status")

    assert "919876500000" not in response.text


async def test_connect_when_disabled_returns_400(client):
    _override(FakeWhatsAppProvider(connected=False), enabled_settings(whatsapp_enabled=False))

    response = await client.post("/api/whatsapp/connect")

    assert response.status_code == 400


async def test_connect_when_enabled_calls_provider_and_returns_status(client):
    provider = FakeWhatsAppProvider(connected=False)
    _override(provider, enabled_settings())

    response = await client.post("/api/whatsapp/connect")

    assert response.status_code == 200
    assert response.json()["status"] == "connected"
    assert provider.connect_call_count == 1


async def test_disconnect_calls_provider(client):
    provider = FakeWhatsAppProvider(connected=True)
    _override(provider, enabled_settings())

    response = await client.post("/api/whatsapp/disconnect")

    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"
    assert provider.disconnect_call_count == 1


async def test_test_notification_disabled_returns_400(client):
    provider = FakeWhatsAppProvider(connected=True)
    _override(provider, enabled_settings(whatsapp_enabled=False))

    response = await client.post("/api/whatsapp/test")

    assert response.status_code == 400
    assert provider.send_call_count == 0


async def test_test_notification_sends_only_to_configured_recipient(client):
    provider = FakeWhatsAppProvider(connected=True)
    _override(provider, enabled_settings(whatsapp_notification_number="+919876500000"))

    response = await client.post("/api/whatsapp/test")
    body = response.json()

    assert body["sent"] is True
    assert body["error_message"] is None
    assert provider.send_call_count == 1
    assert provider.sent_messages[0][0] == "919876500000"


async def test_test_notification_request_accepts_no_recipient_field():
    """Structural proof (Phase 6E spec section 10): the route function has
    no request body parameter at all, so there is no field a caller could
    ever populate to redirect the test message."""
    import inspect

    from app.api.routes.whatsapp import whatsapp_test

    params = inspect.signature(whatsapp_test).parameters
    assert "recipient" not in params
    assert "to" not in params
    assert "phone" not in params


async def test_test_notification_failure_is_reported_not_silently_swallowed(client):
    provider = FakeWhatsAppProvider(connected=False)  # send_message will raise WhatsAppNotConnectedError
    _override(provider, enabled_settings())

    response = await client.post("/api/whatsapp/test")
    body = response.json()

    assert response.status_code == 200
    assert body["sent"] is False
    assert body["error_message"]


async def test_notification_history_includes_application_details_and_masks_recipient(client, db_session):
    queue_item = await _make_queue_item(db_session, "https://example.com/job/1")
    application = await job_application_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        company_name="Google",
        role_title="Software Engineer",
        job_url="https://example.com/job/1",
        application_url="https://example.com/apply/1",
        resume_id=None,
        resume_name="SDE_Resume.pdf",
        status=ApplicationStatus.SUBMITTED,
    )
    await application_notification_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        job_application_id=application.id,
        channel=NotificationChannel.WHATSAPP,
        recipient="919876500000",
        message="test message",
        status=NotificationStatus.SENT,
    )
    _override(FakeWhatsAppProvider(connected=True), enabled_settings())

    response = await client.get("/api/whatsapp/notifications")
    body = response.json()

    assert response.status_code == 200
    assert len(body) == 1
    entry = body[0]
    assert entry["company_name"] == "Google"
    assert entry["role_title"] == "Software Engineer"
    assert entry["recipient"] != "919876500000"
    assert "919876500000" not in response.text


async def test_retry_failed_notification_transitions_to_sent(client, db_session):
    queue_item = await _make_queue_item(db_session, "https://example.com/job/2")
    application = await job_application_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        company_name="Acme",
        role_title="Backend Engineer",
        job_url="https://example.com/job/2",
        application_url=None,
        resume_id=None,
        resume_name="resume.pdf",
        status=ApplicationStatus.SUBMITTED,
    )
    notification = await application_notification_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        job_application_id=application.id,
        channel=NotificationChannel.WHATSAPP,
        recipient="919876500000",
        message="a previously failed message",
        status=NotificationStatus.FAILED,
        error_message="WhatsApp is not connected.",
    )
    notification_id = notification.id
    provider = FakeWhatsAppProvider(connected=True)
    _override(provider, enabled_settings())

    response = await client.post(f"/api/whatsapp/notifications/{notification_id}/retry")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "sent"
    assert provider.send_call_count == 1


async def test_retry_already_sent_notification_is_idempotent(client, db_session):
    queue_item = await _make_queue_item(db_session, "https://example.com/job/3")
    application = await job_application_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        company_name="Acme",
        role_title="Backend Engineer",
        job_url="https://example.com/job/3",
        application_url=None,
        resume_id=None,
        resume_name="resume.pdf",
        status=ApplicationStatus.SUBMITTED,
    )
    notification = await application_notification_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        job_application_id=application.id,
        channel=NotificationChannel.WHATSAPP,
        recipient="919876500000",
        message="already delivered",
        status=NotificationStatus.SENT,
        message_id="already-sent-1",
    )
    notification_id = notification.id
    provider = FakeWhatsAppProvider(connected=True)
    _override(provider, enabled_settings())

    response = await client.post(f"/api/whatsapp/notifications/{notification_id}/retry")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "sent"
    assert provider.send_call_count == 0  # never re-sent


async def test_retry_unknown_notification_returns_404(client):
    _override(FakeWhatsAppProvider(connected=True), enabled_settings())
    fake_id = "00000000-0000-0000-0000-000000000000"

    response = await client.post(f"/api/whatsapp/notifications/{fake_id}/retry")

    assert response.status_code == 404
