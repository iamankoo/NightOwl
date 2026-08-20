"""Plain data shapes shared across the Gmail integration - not
SQLAlchemy models, not Pydantic API schemas (see app/gmail/api_schemas.py
for those). Kept provider-agnostic so GoogleGmailProvider and the test
double (tests/gmail/conftest.py::FakeGmailProvider) return identical
shapes.
"""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class GmailMessageSummary:
    """A search-result row - cheap, no full body."""

    message_id: str
    thread_id: str
    sender: str
    subject: str
    snippet: str
    received_at: datetime


@dataclass
class GmailMessage:
    """A full message - only fetched for candidates that already passed
    relevance ranking (see app/gmail/relevance.py), never the whole
    mailbox."""

    message_id: str
    thread_id: str
    sender: str
    subject: str
    body_text: str
    received_at: datetime


@dataclass
class GmailSearchQuery:
    """Narrow search constraints - never "fetch everything". See
    app/gmail/search_service.py."""

    sender_candidates: list[str] = field(default_factory=list)
    subject_keywords: list[str] = field(default_factory=list)
    domain: str | None = None
    received_after: datetime | None = None
    max_results: int = 10


@dataclass
class TokenResponse:
    access_token: str
    refresh_token: str | None
    expires_in: int
    scope: str


@dataclass
class GmailAttachment:
    filename: str
    content: bytes
    mime_type: str


@dataclass
class GmailSendRequest:
    """Phase 6D - an outbound message. `to`/`subject`/`body_text` are
    already-rendered, final text (see app/outreach/composer.py); this
    module has no knowledge of templates or candidate data at all, only a
    finished message to hand to Gmail."""

    to: str
    subject: str
    body_text: str
    attachment: GmailAttachment | None = None


@dataclass
class GmailSendResult:
    """Only ever constructed after Gmail's API confirms the send - never
    fabricated on a guess (see the Phase 6D spec's "never report success
    without provider confirmation")."""

    message_id: str
    thread_id: str
