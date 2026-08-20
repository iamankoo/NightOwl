"""API-level tests for /api/gmail/* - exercises the real route ->
GmailConnectionService dependency chain, with GmailConnectionService's
own collaborators (GoogleOAuthClient, BrowserManager) swapped via
dependency_overrides so no real Google endpoint or real Chromium window
is needed.
"""
import httpx
import pytest_asyncio

from app.api.deps import get_gmail_connection_service
from app.core.config import get_settings
from app.core.crypto import TokenCipher
from app.gmail.connection_service import GmailConnectionService
from app.gmail.oauth_client import GoogleOAuthClient
from app.main import app
from tests.gmail.test_connection_service import (
    FakeBrowserManager,
    make_settings,
    token_handler,
)


@pytest_asyncio.fixture
async def gmail_service_override():
    settings = make_settings()
    oauth_client = GoogleOAuthClient(settings, transport=httpx.MockTransport(token_handler()))
    cipher = TokenCipher(settings)
    service = GmailConnectionService(
        settings, oauth_client, FakeBrowserManager(), cipher, transport=httpx.MockTransport(token_handler())
    )
    app.dependency_overrides[get_gmail_connection_service] = lambda: service
    # /connect itself also reads Settings.gmail_enabled directly (not
    # via the service) - see the disabled-by-default test below.
    app.dependency_overrides[get_settings] = lambda: settings
    yield service
    app.dependency_overrides.pop(get_gmail_connection_service, None)
    app.dependency_overrides.pop(get_settings, None)


async def test_status_defaults_to_disconnected(client, gmail_service_override):
    response = await client.get("/api/gmail/status")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "disconnected"
    assert body["email_address"] is None
    assert "access_token" not in body
    assert "refresh_token" not in body


async def test_connect_refuses_when_gmail_disabled(client, gmail_service_override):
    settings = make_settings(gmail_enabled=False)
    app.dependency_overrides[get_settings] = lambda: settings

    response = await client.post("/api/gmail/connect")

    assert response.status_code == 400
    assert "disabled" in response.json()["detail"].lower()


async def test_connect_returns_authorization_url_and_sets_authorizing(client, gmail_service_override):
    response = await client.post("/api/gmail/connect")
    assert response.status_code == 200
    body = response.json()
    assert "accounts.google.com" in body["authorization_url"]
    assert body["status"] == "authorizing"

    status_response = await client.get("/api/gmail/status")
    assert status_response.json()["status"] == "authorizing"


async def test_oauth_callback_completes_and_shows_html(client, gmail_service_override):
    connect_response = await client.post("/api/gmail/connect")
    auth_url = connect_response.json()["authorization_url"]
    state = auth_url.split("state=")[1].split("&")[0]

    callback_response = await client.get("/api/gmail/oauth/callback", params={"code": "fake-code", "state": state})
    assert callback_response.status_code == 200
    assert "Gmail connected" in callback_response.text

    status_response = await client.get("/api/gmail/status")
    body = status_response.json()
    assert body["status"] == "connected"
    assert body["email_address"] == "candidate@gmail.com"


async def test_oauth_callback_with_bad_state_returns_error_page(client, gmail_service_override):
    await client.post("/api/gmail/connect")
    response = await client.get("/api/gmail/oauth/callback", params={"code": "x", "state": "wrong"})
    assert response.status_code == 400
    assert "failed" in response.text.lower()


async def test_oauth_callback_when_user_cancels(client, gmail_service_override):
    response = await client.get("/api/gmail/oauth/callback", params={"error": "access_denied"})
    assert response.status_code == 200
    assert "cancelled" in response.text.lower()


async def test_disconnect(client, gmail_service_override):
    connect_response = await client.post("/api/gmail/connect")
    state = connect_response.json()["authorization_url"].split("state=")[1].split("&")[0]
    await client.get("/api/gmail/oauth/callback", params={"code": "fake-code", "state": state})

    response = await client.post("/api/gmail/disconnect")
    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"


async def test_test_connection_when_disconnected_reports_disconnected(client, gmail_service_override):
    response = await client.post("/api/gmail/test-connection")
    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"


async def test_test_connection_when_connected_succeeds(client, gmail_service_override):
    connect_response = await client.post("/api/gmail/connect")
    state = connect_response.json()["authorization_url"].split("state=")[1].split("&")[0]
    await client.get("/api/gmail/oauth/callback", params={"code": "fake-code", "state": state})

    response = await client.post("/api/gmail/test-connection")
    assert response.status_code == 200
    assert response.json()["status"] == "connected"
