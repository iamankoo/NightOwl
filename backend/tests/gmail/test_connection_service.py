"""GmailConnectionService tests - the OAuth lifecycle, token refresh,
and encryption-at-rest, all against httpx.MockTransport (no real Google
endpoint) and a fake BrowserManager double (no real Chromium needed to
prove "a dedicated browser window was opened with the auth URL" - that
specific browser-launches-a-real-window behavior is covered manually,
never in CI, exactly like the ChatGPT browser provider's precedent).
"""
import dataclasses

import httpx
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.core.crypto import TokenCipher
from app.db.repositories import gmail_repository
from app.gmail.connection_service import GmailConnectionService
from app.gmail.exceptions import (
    GmailAuthRequiredError,
    GmailNotConnectedError,
    GmailOAuthStateError,
)
from app.gmail.oauth_client import GoogleOAuthClient
from app.models.gmail_connection import GmailConnectionStatus


class FakePage:
    def __init__(self, context):
        self.context = context

    async def goto(self, url, wait_until=None):
        self.context.navigated_to = url


class FakeContext:
    def __init__(self):
        self.pages: list[FakePage] = []
        self.navigated_to: str | None = None

    async def new_page(self):
        page = FakePage(self)
        self.pages.append(page)
        return page


class FakeBrowserManager:
    def __init__(self):
        self.opened_profile_dirs: list[str] = []
        self.last_context: FakeContext | None = None

    async def new_persistent_context(self, profile_dir: str):
        self.opened_profile_dirs.append(profile_dir)
        self.last_context = FakeContext()
        return self.last_context


def make_settings(**overrides) -> Settings:
    defaults = dict(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_enabled=True,
        gmail_client_id="test-client-id",
        gmail_client_secret="test-client-secret",
        gmail_redirect_uri="http://localhost:8000/api/gmail/oauth/callback",
        gmail_token_encryption_key=Fernet.generate_key().decode(),
        gmail_browser_profile_dir="./storage/test_gmail_profile",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def token_handler(access_token="fake-access-token", refresh_token="fake-refresh-token", expires_in=3600, status_code=200):
    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            if status_code != 200:
                return httpx.Response(status_code, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_in": expires_in,
                    "scope": "https://www.googleapis.com/auth/gmail.readonly",
                },
            )
        if "gmail.googleapis.com/gmail/v1/users/me/profile" in str(request.url):
            return httpx.Response(200, json={"emailAddress": "candidate@gmail.com"})
        return httpx.Response(404, json={"error": "not_found"})

    return handler


def make_service(settings, handler, browser_manager=None):
    oauth_client = GoogleOAuthClient(settings, transport=httpx.MockTransport(handler))
    cipher = TokenCipher(settings)
    return GmailConnectionService(
        settings, oauth_client, browser_manager or FakeBrowserManager(), cipher, transport=httpx.MockTransport(handler)
    )


async def test_start_authorization_opens_dedicated_browser_and_persists_state(db_session):
    settings = make_settings()
    browser_manager = FakeBrowserManager()
    service = make_service(settings, token_handler(), browser_manager)

    auth_url = await service.start_authorization(db_session)

    assert "accounts.google.com" in auth_url
    assert "test-client-id" in auth_url
    assert browser_manager.opened_profile_dirs == [settings.gmail_browser_profile_dir]
    assert browser_manager.last_context.navigated_to == auth_url

    connection = await gmail_repository.get_or_create_connection(db_session)
    assert connection.status == GmailConnectionStatus.AUTHORIZING
    assert connection.oauth_state is not None


async def test_oauth_callback_completes_connection_and_never_stores_plaintext(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    auth_url = await service.start_authorization(db_session)
    state = auth_url.split("state=")[1].split("&")[0]

    info = await service.handle_oauth_callback(db_session, code="fake-code", state=state)

    assert info.status == GmailConnectionStatus.CONNECTED
    assert info.email_address == "candidate@gmail.com"

    connection = await gmail_repository.get_or_create_connection(db_session)
    assert connection.access_token_encrypted is not None
    assert "fake-access-token" not in connection.access_token_encrypted
    assert connection.oauth_state is None


async def test_oauth_callback_rejects_mismatched_state(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    await service.start_authorization(db_session)

    with pytest.raises(GmailOAuthStateError):
        await service.handle_oauth_callback(db_session, code="fake-code", state="wrong-state")

    connection = await gmail_repository.get_or_create_connection(db_session)
    assert connection.status == GmailConnectionStatus.ERROR


async def test_oauth_callback_handles_google_rejecting_the_code(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler(status_code=400))
    auth_url = await service.start_authorization(db_session)
    state = auth_url.split("state=")[1].split("&")[0]

    with pytest.raises(GmailAuthRequiredError):
        await service.handle_oauth_callback(db_session, code="bad-code", state=state)

    connection = await gmail_repository.get_or_create_connection(db_session)
    assert connection.status == GmailConnectionStatus.AUTH_REQUIRED


async def test_disconnect_clears_tokens(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    auth_url = await service.start_authorization(db_session)
    state = auth_url.split("state=")[1].split("&")[0]
    await service.handle_oauth_callback(db_session, code="fake-code", state=state)

    info = await service.disconnect(db_session)

    assert info.status == GmailConnectionStatus.DISCONNECTED
    connection = await gmail_repository.get_or_create_connection(db_session)
    assert connection.access_token_encrypted is None
    assert connection.refresh_token_encrypted is None


async def test_status_never_exposes_a_token(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    auth_url = await service.start_authorization(db_session)
    state = auth_url.split("state=")[1].split("&")[0]
    await service.handle_oauth_callback(db_session, code="fake-code", state=state)

    info = await service.status(db_session)
    assert not hasattr(info, "access_token")
    assert not hasattr(info, "refresh_token")
    field_names = {f.name for f in dataclasses.fields(info)}
    assert not any("token" in name for name in field_names)


async def test_get_valid_access_token_without_connection_raises(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    with pytest.raises(GmailNotConnectedError):
        await service.get_valid_access_token(db_session)


async def test_get_valid_access_token_refreshes_when_expired(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler(expires_in=-100))  # already expired on connect
    auth_url = await service.start_authorization(db_session)
    state = auth_url.split("state=")[1].split("&")[0]
    await service.handle_oauth_callback(db_session, code="fake-code", state=state)

    token = await service.get_valid_access_token(db_session)
    assert token == "fake-access-token"  # refreshed via the same mock handler


async def test_test_connection_reports_error_when_disconnected(db_session):
    settings = make_settings()
    service = make_service(settings, token_handler())
    info = await service.test_connection(db_session)
    assert info.status == GmailConnectionStatus.DISCONNECTED
