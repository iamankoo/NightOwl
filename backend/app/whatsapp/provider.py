"""WhatsApp transport abstraction - WhatsAppNotificationService/
WhatsAppConnectionService depend on this interface only, never on a
concrete provider (mirrors app/gmail/provider.py exactly).
LocalWhatsAppServiceProvider (app/whatsapp/local_service_provider.py) is
the real implementation, talking to the separate local Node/Baileys
process over HTTP; tests use a deterministic fake
(tests/whatsapp/conftest.py::FakeWhatsAppProvider) so automated tests
never depend on a real WhatsApp account.

This is a pure message-transport interface - it knows nothing about
JobApplication, message templates, or duplicate protection. Only
WhatsAppNotificationService constructs application-notification text and
decides when to send; the provider just moves already-composed text to an
already-connected account.
"""
import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


class WhatsAppConnectionStatus(str, enum.Enum):
    DISABLED = "disabled"
    DISCONNECTED = "disconnected"
    AUTH_REQUIRED = "auth_required"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"


@dataclass
class WhatsAppStatusInfo:
    status: WhatsAppConnectionStatus
    # Base64 data-URL QR image - set only while status is AUTH_REQUIRED,
    # never persisted, never logged.
    qr: str | None
    # The DEDICATED sending account's number (e.g. "919876543210") -
    # never the notification recipient. Masked before ever reaching the
    # API response (see app/whatsapp/api_schemas.py).
    account: str | None
    error_message: str | None
    last_connected_at: datetime | None


@dataclass
class WhatsAppSendResult:
    # Only ever constructed after the provider confirms the send - never
    # fabricated on a guess (mirrors GmailSendResult's contract).
    message_id: str | None


class WhatsAppProvider(ABC):
    @abstractmethod
    async def status(self) -> WhatsAppStatusInfo: ...

    @abstractmethod
    async def connect(self) -> WhatsAppStatusInfo:
        """Idempotent - starts (or returns the status of an already
        in-progress) connection. May return AUTH_REQUIRED with a QR code
        that a human must scan with the DEDICATED WhatsApp account -
        never automated."""

    @abstractmethod
    async def disconnect(self) -> WhatsAppStatusInfo:
        """Explicit, user-initiated full logout - clears the local
        session, so the next connect() requires a fresh QR scan."""

    @abstractmethod
    async def send_message(self, to: str, text: str) -> WhatsAppSendResult:
        """Sends `text` to `to` (already-normalized digits, no "+").
        Implementations must raise (never fabricate a result) on any
        failure - see app/whatsapp/exceptions.py."""
