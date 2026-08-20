"""Pydantic response schemas for the Gmail API - deliberately built from
ConnectionInfo (safe metadata only), never from the GmailConnection ORM
row directly, so an access/refresh token can never accidentally leak
into a response even if a field is added to the model later.
"""
from datetime import datetime

from pydantic import BaseModel

from app.gmail.connection_service import ConnectionInfo
from app.models.gmail_connection import GmailConnectionStatus


class GmailStatusResponse(BaseModel):
    status: GmailConnectionStatus
    email_address: str | None
    scopes: list[str]
    last_verified_at: datetime | None
    error_message: str | None
    # Phase 6D - whether this connection has also been granted the
    # separate gmail.send scope (see GmailConnectionService.has_send_scope).
    # False for every Phase 6C-only (read-only) connection.
    send_authorized: bool = False

    @classmethod
    def from_info(cls, info: ConnectionInfo, send_authorized: bool = False) -> "GmailStatusResponse":
        return cls(
            status=info.status,
            email_address=info.email_address,
            scopes=info.scopes,
            last_verified_at=info.last_verified_at,
            error_message=info.error_message,
            send_authorized=send_authorized,
        )


class GmailConnectResponse(BaseModel):
    authorization_url: str
    status: GmailConnectionStatus
