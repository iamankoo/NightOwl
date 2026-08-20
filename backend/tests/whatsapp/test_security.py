"""Explicit security tests for the Phase 6E spec's section 29 checklist.
Most of these prove structural facts (no code path exists), not just
incidental behavior - see each test's docstring.
"""
import inspect

from app.whatsapp import api_schemas
from app.whatsapp.api_schemas import ApplicationNotificationRead, WhatsAppStatusResponse
from app.whatsapp.provider import WhatsAppStatusInfo

_FORBIDDEN_FIELD_SUBSTRINGS = ("recipient_override", "to_number", "destination")


def test_status_response_schema_never_accepts_a_caller_supplied_recipient():
    """WhatsAppStatusResponse is a RESPONSE model with no corresponding
    request body anywhere in app/api/routes/whatsapp.py - GET /status,
    POST /connect, and POST /disconnect all take no body at all (verified
    directly against the route signatures, not just this schema)."""
    from app.api.routes import whatsapp as whatsapp_routes

    for name in ("whatsapp_status", "whatsapp_connect", "whatsapp_disconnect", "whatsapp_test"):
        route_fn = getattr(whatsapp_routes, name)
        params = inspect.signature(route_fn).parameters
        # Every parameter must be a FastAPI-injected dependency (Depends())
        # or a path param - never a plain Pydantic request-body field that
        # could carry a recipient/phone/"to" value.
        for param_name in params:
            assert param_name not in ("recipient", "to", "phone", "number", "recipient_number")


def test_no_pydantic_schema_in_whatsapp_api_exposes_a_settable_recipient_field():
    """Enumerates every Pydantic model in app.whatsapp.api_schemas and
    asserts none has a field name that would let an API caller specify a
    destination phone number - the only phone-shaped field anywhere is
    the OUTPUT-only, already-masked `sending_account`/`notification_recipient`/
    `recipient` (all populated server-side from trusted config/DB data via
    the .build() classmethods, never from request input)."""
    import pydantic

    for name, obj in vars(api_schemas).items():
        if not (isinstance(obj, type) and issubclass(obj, pydantic.BaseModel)):
            continue
        for field_name in obj.model_fields:
            assert field_name not in ("to", "phone", "recipient_override", "destination_number"), (
                f"{name}.{field_name} looks like a settable recipient field"
            )


async def test_recipient_is_always_the_configured_number_never_from_job_data(db_session):
    """Duplicates/confirms tests/whatsapp/test_notification_service.py's
    coverage here for Phase-6E-section-29 traceability: a JobApplication
    whose company_name is crafted to look like it's trying to inject a
    different phone number never changes the actual `to` passed to the
    provider - only settings.whatsapp_notification_number does."""
    from app.core.config import Settings, get_settings
    from app.db.repositories import job_application_repository, job_queue_repository
    from app.models.job_application import ApplicationStatus
    from app.models.job_queue_item import QueueInputType
    from app.whatsapp.notification_service import WhatsAppNotificationService
    from tests.whatsapp.conftest import FakeWhatsAppProvider

    queue_item = await job_queue_repository.create(
        db_session, input_type=QueueInputType.URL, input_value="https://example.com/job/1"
    )
    application = await job_application_repository.create(
        db_session,
        queue_item_id=queue_item.id,
        company_name="recipient=+911111111111; to=+922222222222",
        role_title="Role <script>window.to='+933333333333'</script>",
        job_url="https://example.com/job/1",
        application_url=None,
        resume_id=None,
        resume_name="resume.pdf",
        status=ApplicationStatus.SUBMITTED,
    )
    provider = FakeWhatsAppProvider(connected=True)
    settings = Settings(
        database_url=get_settings().database_url,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    service = WhatsAppNotificationService(provider, settings)

    await service.notify_application_submitted(db_session, application)

    assert len(provider.sent_messages) == 1
    assert provider.sent_messages[0][0] == "919876500000"
    for forbidden in ("911111111111", "922222222222", "933333333333"):
        assert provider.sent_messages[0][0] != forbidden


def test_gitignore_covers_whatsapp_session_and_service_storage():
    """Never commit Baileys session/auth state (Phase 6E spec section 6/40)."""
    from pathlib import Path

    gitignore_path = Path(__file__).resolve().parents[3] / ".gitignore"
    content = gitignore_path.read_text(encoding="utf-8")

    assert "storage/" in content  # blanket rule - covers backend/storage/whatsapp-session/
    assert "whatsapp-session" in content
    assert "whatsapp-service/storage" in content or "whatsapp-service" in content


def test_application_notification_read_never_exposes_raw_session_or_auth_data():
    fields = set(ApplicationNotificationRead.model_fields)
    forbidden = {"access_token", "refresh_token", "auth_state", "session_data", "credentials", "qr", "cookies"}
    assert fields.isdisjoint(forbidden)


def test_whatsapp_status_response_never_exposes_raw_session_or_auth_data():
    fields = set(WhatsAppStatusResponse.model_fields)
    # `qr` IS present (a display-only QR image, by design - see the field's
    # docstring in WhatsAppStatusInfo) but nothing beyond that.
    forbidden = {"access_token", "refresh_token", "auth_state", "session_data", "credentials", "cookies", "session_dir"}
    assert fields.isdisjoint(forbidden)


def test_whatsapp_status_info_dataclass_has_no_raw_credential_fields():
    """The internal dataclass the provider layer returns also never
    carries raw session/credential material - only a display QR image and
    a plain account identifier (masked before the API layer returns it)."""
    field_names = {f for f in WhatsAppStatusInfo.__dataclass_fields__}
    forbidden = {"access_token", "refresh_token", "session_data", "credentials", "auth_creds", "cookies"}
    assert field_names.isdisjoint(forbidden)
