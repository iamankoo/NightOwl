"""A single Gmail OAuth connection's SAFE metadata (email address,
status, scopes, timestamps) plus encrypted token material (see
app/core/crypto.py) - never a plaintext password, and access/refresh
tokens are never serialized into an API response (see
app/gmail/api_schemas.py). NightOwl is a local single-user app, so this
is a singleton row (get-or-create), the same pattern as CandidateProfile.
"""
import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class GmailConnectionStatus(str, enum.Enum):
    DISCONNECTED = "disconnected"
    AUTHORIZING = "authorizing"
    CONNECTED = "connected"
    AUTH_REQUIRED = "auth_required"
    ERROR = "error"


class GmailConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "gmail_connections"

    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="gmail")
    email_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[GmailConnectionStatus] = mapped_column(
        Enum(
            GmailConnectionStatus,
            name="gmail_connection_status",
            native_enum=False,
            values_callable=lambda ec: [m.value for m in ec],
        ),
        nullable=False,
        default=GmailConnectionStatus.DISCONNECTED,
    )
    scopes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Encrypted (see app/core/crypto.py::TokenCipher) - never plaintext,
    # never serialized into any API response.
    access_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # CSRF-protection state for an in-flight authorization request only -
    # cleared once the callback completes (successfully or not); never a
    # long-lived secret.
    oauth_state: Mapped[str | None] = mapped_column(String(255), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
