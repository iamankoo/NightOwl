"""Real WhatsAppProvider implementation - a thin httpx REST client for the
separate local whatsapp-service/ Node process (Baileys), never a second
in-process WhatsApp automation. Mirrors app/gmail/google_provider.py's
"Python owns none of the underlying protocol" pattern exactly - this class
has zero knowledge of Baileys/WhatsApp Web internals, only four HTTP
calls.
"""
from datetime import datetime

import httpx

from app.whatsapp.exceptions import (
    WhatsAppNotConnectedError,
    WhatsAppRecipientNotAllowedError,
    WhatsAppSendFailedError,
    WhatsAppUnavailableError,
)
from app.whatsapp.provider import WhatsAppConnectionStatus, WhatsAppProvider, WhatsAppSendResult, WhatsAppStatusInfo


def _to_status_info(payload: dict) -> WhatsAppStatusInfo:
    last_connected_at = payload.get("lastConnectedAt")
    return WhatsAppStatusInfo(
        status=WhatsAppConnectionStatus(payload["status"]),
        qr=payload.get("qr"),
        account=payload.get("account"),
        error_message=payload.get("errorMessage"),
        last_connected_at=datetime.fromisoformat(last_connected_at) if last_connected_at else None,
    )


class LocalWhatsAppServiceProvider(WhatsAppProvider):
    def __init__(
        self,
        base_url: str,
        service_token: str = "",
        transport: httpx.BaseTransport | None = None,
        timeout: float = 15.0,
    ):
        self._base_url = base_url.rstrip("/")
        headers = {"x-nightowl-token": service_token} if service_token else {}
        self._http = httpx.AsyncClient(transport=transport, headers=headers, timeout=timeout)

    async def status(self) -> WhatsAppStatusInfo:
        try:
            response = await self._http.get(f"{self._base_url}/status")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WhatsAppUnavailableError(f"Could not reach the local WhatsApp service: {exc}") from exc
        return _to_status_info(response.json())

    async def connect(self) -> WhatsAppStatusInfo:
        try:
            response = await self._http.post(f"{self._base_url}/connect")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WhatsAppUnavailableError(f"Could not reach the local WhatsApp service: {exc}") from exc
        return _to_status_info(response.json())

    async def disconnect(self) -> WhatsAppStatusInfo:
        try:
            response = await self._http.post(f"{self._base_url}/disconnect")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WhatsAppUnavailableError(f"Could not reach the local WhatsApp service: {exc}") from exc
        return _to_status_info(response.json())

    async def send_message(self, to: str, text: str) -> WhatsAppSendResult:
        try:
            response = await self._http.post(f"{self._base_url}/send", json={"to": to, "text": text})
        except httpx.HTTPError as exc:
            raise WhatsAppUnavailableError(f"Could not reach the local WhatsApp service: {exc}") from exc

        if response.status_code == 409:
            raise WhatsAppNotConnectedError("WhatsApp is not connected.")
        if response.status_code == 403:
            raise WhatsAppRecipientNotAllowedError(response.json().get("error", "Recipient not allowed."))
        if response.status_code >= 400:
            raise WhatsAppSendFailedError(f"WhatsApp send failed (status {response.status_code}): {response.text}")

        payload = response.json()
        return WhatsAppSendResult(message_id=payload.get("messageId"))

    async def aclose(self) -> None:
        await self._http.aclose()
