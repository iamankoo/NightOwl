"""Shared fixtures for the Gmail-integration test suite. Automated tests
MUST NOT depend on a real Gmail account (see the Phase 6C spec) -
FakeGmailProvider is a deterministic in-memory GmailProvider double
seeded with fixture messages; GoogleOAuthClient/GoogleGmailProvider are
still exercised directly elsewhere, but always via httpx.MockTransport
(the project's standard mocking pattern - see
app/agents/clients/ollama_client.py), never a real network call.
"""
import functools
import http.server
import threading
from datetime import datetime
from pathlib import Path

import pytest
import pytest_asyncio

from app.browser.manager import BrowserManager
from app.core.config import Settings
from app.gmail.dto import (
    GmailMessage,
    GmailMessageSummary,
    GmailSearchQuery,
    GmailSendRequest,
    GmailSendResult,
)
from app.gmail.provider import GmailProvider

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def fixture_server_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIXTURES_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def browser_settings() -> Settings:
    return Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        playwright_headless=True,
        playwright_timeout_ms=10_000,
        playwright_navigation_timeout_ms=10_000,
    )


@pytest_asyncio.fixture
async def browser_manager(browser_settings):
    manager = BrowserManager(browser_settings)
    yield manager
    await manager.shutdown()


class FakeGmailProvider(GmailProvider):
    """Seed with a list of GmailMessage (full messages) - search_messages
    returns them as summaries (optionally filtered by the query's
    sender/subject-keyword/time-window constraints, mirroring how a real
    Gmail `q=` search would narrow results) and get_message returns the
    matching full message. Tracks calls for tests that assert dedup/
    polling behavior.
    """

    def __init__(self, messages: list[GmailMessage] | None = None):
        self.messages = messages or []
        self.search_call_count = 0
        self.get_message_call_count = 0
        # Phase 6D - every send_message() call, for assertions (never a
        # real Gmail send in automated tests - see the Phase 6C/6D specs).
        self.sent_messages: list[GmailSendRequest] = []
        self.send_call_count = 0
        # Test hook: set to an Exception instance to make the next
        # send_message() call raise it instead of succeeding.
        self.next_send_error: Exception | None = None
        self._next_message_id = 1

    def add(self, message: GmailMessage) -> None:
        self.messages.append(message)

    async def search_messages(self, query: GmailSearchQuery) -> list[GmailMessageSummary]:
        self.search_call_count += 1
        results = []
        for message in self.messages:
            if query.received_after and message.received_at < query.received_after:
                continue
            results.append(
                GmailMessageSummary(
                    message_id=message.message_id,
                    thread_id=message.thread_id,
                    sender=message.sender,
                    subject=message.subject,
                    snippet=message.body_text[:100],
                    received_at=message.received_at,
                )
            )
        return results[: query.max_results]

    async def get_message(self, message_id: str) -> GmailMessage:
        self.get_message_call_count += 1
        for message in self.messages:
            if message.message_id == message_id:
                return message
        raise KeyError(f"No fake message with id {message_id!r}")

    async def send_message(self, request: GmailSendRequest) -> GmailSendResult:
        self.send_call_count += 1
        if self.next_send_error is not None:
            error, self.next_send_error = self.next_send_error, None
            raise error
        self.sent_messages.append(request)
        message_id = f"fake-sent-{self._next_message_id}"
        self._next_message_id += 1
        return GmailSendResult(message_id=message_id, thread_id=message_id)


def make_message(
    message_id: str,
    sender: str,
    subject: str,
    body_text: str,
    received_at: datetime,
    thread_id: str | None = None,
) -> GmailMessage:
    return GmailMessage(
        message_id=message_id,
        thread_id=thread_id or message_id,
        sender=sender,
        subject=subject,
        body_text=body_text,
        received_at=received_at,
    )


@pytest.fixture
def fake_gmail_provider() -> FakeGmailProvider:
    return FakeGmailProvider()


def make_browser_service(browser_manager: BrowserManager, settings: Settings):
    from app.browser.browser_service import BrowserService, SessionStore
    from app.browser.field_mapper import FieldMapper
    from app.browser.form_detector import FormDetector
    from app.browser.form_filler import FormFiller
    from app.browser.page_inspector import PageInspector

    class _NoAnswerer:
        async def answer(self, *args, **kwargs):
            raise AssertionError("This test's fixtures never require the contextual-answer provider")

    inspector = PageInspector()
    detector = FormDetector()
    filler = FormFiller()
    mapper = FieldMapper(_NoAnswerer())
    return BrowserService(browser_manager, inspector, detector, mapper, filler, SessionStore(), settings)
