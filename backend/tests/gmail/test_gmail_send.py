"""GoogleGmailProvider.send_message tests (Phase 6D spec section 39) -
against httpx.MockTransport only, exactly like every other Gmail REST
call in this project (see app/gmail/oauth_client.py's docstring);
never a real Gmail account.
"""
import base64
import json
from email import message_from_bytes

import httpx
import pytest

from app.gmail.dto import GmailAttachment, GmailSendRequest
from app.gmail.exceptions import GmailSendFailedError, GmailUnavailableError
from app.gmail.google_provider import GoogleGmailProvider


def make_provider(handler) -> GoogleGmailProvider:
    async def _token() -> str:
        return "fake-access-token"

    return GoogleGmailProvider(_token, transport=httpx.MockTransport(handler))


async def test_send_message_posts_base64_raw_mime_and_returns_result():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert "gmail.googleapis.com/gmail/v1/users/me/messages/send" in str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "msg-1", "threadId": "thread-1"})

    provider = make_provider(handler)
    result = await provider.send_message(
        GmailSendRequest(to="recruiter@acme.com", subject="Hello", body_text="Hi there.")
    )

    assert result.message_id == "msg-1"
    assert result.thread_id == "thread-1"

    raw = base64.urlsafe_b64decode(captured["body"]["raw"])
    message = message_from_bytes(raw)
    assert message["To"] == "recruiter@acme.com"
    assert message["Subject"] == "Hello"
    assert "Hi there." in message.get_payload(decode=True).decode("utf-8")


async def test_send_message_with_attachment_produces_multipart_mime_with_filename():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "msg-2", "threadId": "thread-2"})

    provider = make_provider(handler)
    await provider.send_message(
        GmailSendRequest(
            to="recruiter@acme.com",
            subject="Application",
            body_text="Please find my resume attached.",
            attachment=GmailAttachment(filename="resume.pdf", content=b"%PDF-fake-content", mime_type="application/pdf"),
        )
    )

    raw = base64.urlsafe_b64decode(captured["body"]["raw"])
    message = message_from_bytes(raw)
    assert message.is_multipart()

    parts = list(message.walk())
    attachment_parts = [p for p in parts if p.get_content_disposition() == "attachment"]
    assert len(attachment_parts) == 1
    assert attachment_parts[0].get_filename() == "resume.pdf"
    assert attachment_parts[0].get_payload(decode=True) == b"%PDF-fake-content"

    text_parts = [p for p in parts if p.get_content_type() == "text/plain"]
    assert any("resume attached" in p.get_payload(decode=True).decode("utf-8") for p in text_parts)


async def test_send_message_raises_on_non_2xx_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="Invalid recipient")

    provider = make_provider(handler)

    with pytest.raises(GmailSendFailedError):
        await provider.send_message(GmailSendRequest(to="bad", subject="x", body_text="y"))


async def test_send_message_raises_gmail_unavailable_on_network_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    provider = make_provider(handler)

    with pytest.raises(GmailUnavailableError):
        await provider.send_message(GmailSendRequest(to="r@example.com", subject="x", body_text="y"))
