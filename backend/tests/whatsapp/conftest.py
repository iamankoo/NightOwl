"""Shared fixtures for the WhatsApp-integration test suite. Automated
tests MUST NOT depend on a real WhatsApp account (see the Phase 6E spec) -
FakeWhatsAppProvider is a deterministic in-memory WhatsAppProvider double
that records every send/connect/disconnect call, mirroring
tests/gmail/conftest.py::FakeGmailProvider's established pattern exactly.
"""
import pytest

from app.whatsapp.exceptions import WhatsAppError, WhatsAppNotConnectedError
from app.whatsapp.provider import WhatsAppConnectionStatus, WhatsAppProvider, WhatsAppSendResult, WhatsAppStatusInfo


class FakeWhatsAppProvider(WhatsAppProvider):
    def __init__(self, connected: bool = True, account: str = "919876500000"):
        self._status = (
            WhatsAppConnectionStatus.CONNECTED if connected else WhatsAppConnectionStatus.DISCONNECTED
        )
        self._account = account if connected else None
        self.sent_messages: list[tuple[str, str]] = []
        self.connect_call_count = 0
        self.disconnect_call_count = 0
        self.send_call_count = 0
        # Test hook: set to an Exception instance to make the next
        # send_message() call raise it instead of succeeding.
        self.next_send_error: Exception | None = None
        self._next_message_id = 1

    def set_connected(self, connected: bool) -> None:
        self._status = WhatsAppConnectionStatus.CONNECTED if connected else WhatsAppConnectionStatus.DISCONNECTED
        self._account = "919876500000" if connected else None

    async def status(self) -> WhatsAppStatusInfo:
        return WhatsAppStatusInfo(
            status=self._status, qr=None, account=self._account, error_message=None, last_connected_at=None
        )

    async def connect(self) -> WhatsAppStatusInfo:
        self.connect_call_count += 1
        self.set_connected(True)
        return await self.status()

    async def disconnect(self) -> WhatsAppStatusInfo:
        self.disconnect_call_count += 1
        self.set_connected(False)
        return await self.status()

    async def send_message(self, to: str, text: str) -> WhatsAppSendResult:
        self.send_call_count += 1
        if self.next_send_error is not None:
            error, self.next_send_error = self.next_send_error, None
            raise error
        if self._status != WhatsAppConnectionStatus.CONNECTED:
            raise WhatsAppNotConnectedError("WhatsApp is not connected.")
        self.sent_messages.append((to, text))
        message_id = f"fake-wa-{self._next_message_id}"
        self._next_message_id += 1
        return WhatsAppSendResult(message_id=message_id)


@pytest.fixture
def fake_whatsapp_provider() -> FakeWhatsAppProvider:
    return FakeWhatsAppProvider(connected=True)
