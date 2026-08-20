"""OutreachSendService tests (Phase 6D spec section 39). Uses
FakeGmailProvider (tests/gmail/conftest.py) so no real Gmail account is
ever involved - only a real GmailConnectionService backed by a real
gmail_connections row (status/scopes), constructed directly the same way
tests/gmail/test_connection_service.py does.
"""
import uuid

import httpx
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.core.crypto import TokenCipher
from app.db.repositories import gmail_repository, outreach_email_repository
from app.gmail.connection_service import GmailConnectionService
from app.gmail.exceptions import GmailSendFailedError
from app.gmail.oauth_client import GoogleOAuthClient
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import OutreachType
from app.models.gmail_connection import GmailConnectionStatus
from app.models.outreach_email import OutreachEmailStatus
from app.outreach.send_service import RESUME_ATTACHMENT_UNSUPPORTED, OutreachSendError, OutreachSendService
from tests.gmail.conftest import FakeGmailProvider


def make_settings(**overrides) -> Settings:
    defaults = dict(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_token_encryption_key=Fernet.generate_key().decode(),
        email_send_enabled=True,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def make_connection_service(settings: Settings) -> GmailConnectionService:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("No real Google network call should happen in these tests")

    oauth_client = GoogleOAuthClient(settings, transport=httpx.MockTransport(refuse))
    cipher = TokenCipher(settings)

    class _NoBrowserManager:
        async def new_persistent_context(self, profile_dir):
            raise AssertionError("Should not open a browser in these tests")

    return GmailConnectionService(settings, oauth_client, _NoBrowserManager(), cipher, transport=httpx.MockTransport(refuse))


async def seed_connection(db, send_authorized: bool, status: GmailConnectionStatus = GmailConnectionStatus.CONNECTED):
    scopes = "https://www.googleapis.com/auth/gmail.readonly"
    if send_authorized:
        scopes += " https://www.googleapis.com/auth/gmail.send"
    connection = await gmail_repository.get_or_create_connection(db)
    await gmail_repository.save(
        db, connection, status=status, email_address="candidate@gmail.com", scopes=scopes
    )


async def create_outreach(db, storage=None, **overrides):
    defaults = dict(
        recipient_email="recruiter@acme.com",
        recipient_name=None,
        company_name="Acme",
        role_title="Backend Engineer",
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        subject="Application for Backend Engineer",
        body="Hello, I would love to join Acme.",
        status=OutreachEmailStatus.READY,
        requires_human_review=False,
    )
    defaults.update(overrides)
    return await outreach_email_repository.create(db, **defaults)


def make_send_service(settings, gmail_provider, connection_service, storage):
    return OutreachSendService(settings, gmail_provider, connection_service, storage)


async def test_send_disabled_blocks_send_without_calling_gmail(db_session, storage):
    settings = make_settings(email_send_enabled=False)
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session)

    with pytest.raises(OutreachSendError, match="disabled"):
        await service.send(db_session, outreach)

    assert provider.send_call_count == 0


async def test_not_send_authorized_blocks_send(db_session, storage):
    settings = make_settings(email_send_enabled=True)
    await seed_connection(db_session, send_authorized=False)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session)

    with pytest.raises(OutreachSendError, match="not authorized"):
        await service.send(db_session, outreach)

    assert provider.send_call_count == 0


async def test_already_sent_refuses_to_resend(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session, status=OutreachEmailStatus.SENT)

    with pytest.raises(OutreachSendError, match="already"):
        await service.send(db_session, outreach)


async def test_requires_human_review_blocks_send(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(
        db_session, requires_human_review=True, review_reason="Availability not resolved."
    )

    with pytest.raises(OutreachSendError, match="Availability not resolved"):
        await service.send(db_session, outreach)

    assert provider.send_call_count == 0


async def test_successful_send_transitions_to_sent(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session)

    result = await service.send(db_session, outreach)

    assert result.outreach_email.status == OutreachEmailStatus.SENT
    assert result.outreach_email.gmail_message_id == "fake-sent-1"
    assert result.outreach_email.sent_at is not None
    assert provider.send_call_count == 1
    assert provider.sent_messages[0].to == "recruiter@acme.com"
    assert provider.sent_messages[0].subject == "Application for Backend Engineer"


async def test_send_failure_marks_failed_never_sent(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    provider.next_send_error = GmailSendFailedError("Gmail rejected recipient")
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session)

    with pytest.raises(OutreachSendError):
        await service.send(db_session, outreach)

    reloaded = await outreach_email_repository.get(db_session, outreach.id)
    assert reloaded.status == OutreachEmailStatus.FAILED
    assert reloaded.error_message is not None
    assert reloaded.status != OutreachEmailStatus.SENT


async def test_duplicate_send_blocked_unless_overridden(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)

    first = await create_outreach(db_session)
    await service.send(db_session, first)

    second = await create_outreach(db_session)
    with pytest.raises(OutreachSendError, match="already"):
        await service.send(db_session, second)
    assert provider.send_call_count == 1

    result = await service.send(db_session, second, override_duplicate=True)
    assert result.outreach_email.status == OutreachEmailStatus.SENT
    assert provider.send_call_count == 2


async def test_resume_attachment_reads_via_storage_backend_never_a_filesystem_path(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)

    from app.db.repositories import resume_repository
    from app.models.resume import ExtractionStatus

    stored_path = storage.save(b"%PDF-fake", "resume.pdf")
    resume = await resume_repository.create_resume(
        db_session,
        original_filename="ada-resume.pdf",
        display_name="Ada Resume",
        file_path=stored_path,
        file_type="pdf",
        file_size=9,
        extraction_status=ExtractionStatus.SUCCESS,
    )
    outreach = await create_outreach(db_session, attach_resume=True, resume_id=resume.id)

    await service.send(db_session, outreach)

    assert provider.send_call_count == 1
    attachment = provider.sent_messages[0].attachment
    assert attachment is not None
    assert attachment.filename == "ada-resume.pdf"
    assert attachment.content == b"%PDF-fake"
    assert attachment.mime_type == "application/pdf"
    # Never a raw filesystem path leaked into what's handed to Gmail.
    assert "\\" not in attachment.filename and "/" not in attachment.filename


async def test_attach_resume_requested_without_resume_id_refuses_before_calling_gmail(db_session, storage):
    settings = make_settings()
    await seed_connection(db_session, send_authorized=True)
    provider = FakeGmailProvider()
    service = make_send_service(settings, provider, make_connection_service(settings), storage)
    outreach = await create_outreach(db_session, attach_resume=True, resume_id=None)

    with pytest.raises(OutreachSendError, match="resume"):
        await service.send(db_session, outreach)

    assert provider.send_call_count == 0


def test_resume_attachment_unsupported_constant_value():
    assert RESUME_ATTACHMENT_UNSUPPORTED == "RESUME_ATTACHMENT_REQUIRES_GMAIL_SEND_SUPPORT"
