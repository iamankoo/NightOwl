"""Gmail abstraction - JobProcessor and every gmail/ service depend on
this interface only, never on a concrete provider. GoogleGmailProvider
(app/gmail/google_provider.py) is the real, REST-based implementation;
tests use a deterministic fake (tests/gmail/conftest.py::FakeGmailProvider)
so automated tests never depend on a real Gmail account - see the Phase
6C spec's "Mock Gmail provider" requirement.
"""
from abc import ABC, abstractmethod

from app.gmail.dto import (
    GmailMessage,
    GmailMessageSummary,
    GmailSearchQuery,
    GmailSendRequest,
    GmailSendResult,
)


class GmailProvider(ABC):
    @abstractmethod
    async def search_messages(self, query: GmailSearchQuery) -> list[GmailMessageSummary]:
        """Narrow search only - never "list the whole mailbox"."""

    @abstractmethod
    async def get_message(self, message_id: str) -> GmailMessage:
        """Full message body - only called for an already relevance-ranked
        candidate, never speculatively for every search result."""

    @abstractmethod
    async def send_message(self, request: GmailSendRequest) -> GmailSendResult:
        """Phase 6D - sends a single already-composed outreach email.
        Implementations must raise rather than fabricate a result on any
        failure (see app/gmail/exceptions.py::GmailSendFailedError) - the
        caller (app/outreach/send_service.py) only ever marks an
        OutreachEmail SENT after this returns successfully."""
