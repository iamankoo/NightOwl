"""Real GmailProvider implementation - talks to the Gmail REST API
directly over httpx (no google-api-python-client dependency, consistent
with this project's existing httpx-everywhere pattern - see
app/agents/clients/ollama_client.py). Takes an injectable
`access_token_provider` callable (bound to
GmailConnectionService.get_valid_access_token, which owns token refresh)
so this class has no knowledge of OAuth/token storage at all - purely a
thin, narrow REST client for the two operations JobProcessor's
verification flow actually needs.
"""
import base64
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime

import httpx

from app.gmail.dto import (
    GmailMessage,
    GmailMessageSummary,
    GmailSearchQuery,
    GmailSendRequest,
    GmailSendResult,
)
from app.gmail.exceptions import GmailSendFailedError, GmailUnavailableError
from app.gmail.provider import GmailProvider

_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def _build_query(query: GmailSearchQuery) -> str:
    """Gmail's search-query mini-language - built narrowly from the
    caller's context, never a blanket "everything" query. See
    app/gmail/search_service.py for how these constraints are chosen."""
    parts: list[str] = []
    if query.sender_candidates:
        sender_clause = " OR ".join(f"from:{addr}" for addr in query.sender_candidates)
        parts.append(f"({sender_clause})")
    if query.subject_keywords:
        subject_clause = " OR ".join(f'subject:"{kw}"' for kw in query.subject_keywords)
        parts.append(f"({subject_clause})")
    if query.received_after:
        parts.append(f"after:{int(query.received_after.timestamp())}")
    return " ".join(parts)


def _header(headers: list[dict], name: str) -> str:
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _decode_body_part(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def _extract_body_text(payload: dict) -> str:
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")
    if mime_type == "text/plain" and body_data:
        return _decode_body_part(body_data)
    for part in payload.get("parts") or []:
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            return _decode_body_part(part["body"]["data"])
    # Fall back to any text/* part (e.g. HTML-only messages) - the
    # verification_detector strips markup before matching either way.
    for part in payload.get("parts") or []:
        if part.get("mimeType", "").startswith("text/") and part.get("body", {}).get("data"):
            return _decode_body_part(part["body"]["data"])
        nested = part.get("parts")
        if nested:
            text = _extract_body_text(part)
            if text:
                return text
    if body_data:
        return _decode_body_part(body_data)
    return ""


class GoogleGmailProvider(GmailProvider):
    def __init__(
        self,
        access_token_provider: Callable[[], Awaitable[str]],
        transport: httpx.BaseTransport | None = None,
        timeout: float = 15.0,
    ):
        self._access_token_provider = access_token_provider
        self._http = httpx.AsyncClient(transport=transport, timeout=timeout)

    async def _headers(self) -> dict:
        token = await self._access_token_provider()
        return {"Authorization": f"Bearer {token}"}

    async def search_messages(self, query: GmailSearchQuery) -> list[GmailMessageSummary]:
        q = _build_query(query)
        try:
            response = await self._http.get(
                f"{_API_BASE}/messages",
                params={"q": q, "maxResults": query.max_results},
                headers=await self._headers(),
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Gmail search failed: {exc}") from exc

        message_ids = [m["id"] for m in response.json().get("messages", [])]
        summaries = []
        for message_id in message_ids:
            summaries.append(await self._get_summary(message_id))
        return summaries

    async def _get_summary(self, message_id: str) -> GmailMessageSummary:
        try:
            response = await self._http.get(
                f"{_API_BASE}/messages/{message_id}",
                params={
                    "format": "metadata",
                    "metadataHeaders": ["From", "Subject", "Date"],
                },
                headers=await self._headers(),
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Failed to fetch Gmail message metadata: {exc}") from exc

        payload = response.json()
        headers = payload.get("payload", {}).get("headers", [])
        return GmailMessageSummary(
            message_id=payload["id"],
            thread_id=payload.get("threadId", payload["id"]),
            sender=_header(headers, "From"),
            subject=_header(headers, "Subject"),
            snippet=payload.get("snippet", ""),
            received_at=_parse_date(_header(headers, "Date")),
        )

    async def get_message(self, message_id: str) -> GmailMessage:
        try:
            response = await self._http.get(
                f"{_API_BASE}/messages/{message_id}",
                params={"format": "full"},
                headers=await self._headers(),
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Failed to fetch Gmail message: {exc}") from exc

        payload = response.json()
        headers = payload.get("payload", {}).get("headers", [])
        return GmailMessage(
            message_id=payload["id"],
            thread_id=payload.get("threadId", payload["id"]),
            sender=_header(headers, "From"),
            subject=_header(headers, "Subject"),
            body_text=_extract_body_text(payload.get("payload", {})),
            received_at=_parse_date(_header(headers, "Date")),
        )

    async def send_message(self, request: GmailSendRequest) -> GmailSendResult:
        raw = _build_mime_message(request)
        encoded = base64.urlsafe_b64encode(raw).decode("ascii")
        try:
            response = await self._http.post(
                f"{_API_BASE}/messages/send",
                json={"raw": encoded},
                headers=await self._headers(),
            )
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Could not reach Gmail to send the message: {exc}") from exc

        if response.status_code >= 400:
            raise GmailSendFailedError(
                f"Gmail rejected the send request (status {response.status_code}): {response.text}"
            )

        payload = response.json()
        return GmailSendResult(
            message_id=payload["id"],
            thread_id=payload.get("threadId", payload["id"]),
        )

    async def aclose(self) -> None:
        await self._http.aclose()


def _build_mime_message(request: GmailSendRequest) -> bytes:
    if request.attachment is not None:
        message = MIMEMultipart()
        message.attach(MIMEText(request.body_text, "plain", "utf-8"))
        maintype, _, subtype = request.attachment.mime_type.partition("/")
        part = MIMEApplication(request.attachment.content, _subtype=subtype or "octet-stream")
        part.add_header("Content-Disposition", "attachment", filename=request.attachment.filename)
        message.attach(part)
    else:
        message = MIMEText(request.body_text, "plain", "utf-8")

    message["To"] = request.to
    message["Subject"] = request.subject
    return message.as_bytes()


def _parse_date(raw: str) -> datetime:
    # Naive UTC throughout this module (matching the rest of the
    # project's datetime.utcnow() convention - see
    # app/gmail/connection_service.py) - email Date headers are
    # genuinely timezone-aware, so they're converted then stripped of
    # tzinfo rather than compared as-is against naive utcnow() elsewhere.
    if not raw:
        return datetime.utcnow()
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return datetime.utcnow()
    if parsed.tzinfo is None:
        return parsed
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)
