"""Owns the Gmail OAuth connection lifecycle: starting authorization,
completing it via the callback, disconnecting, reporting safe status,
testing the connection, and handing out a currently-valid access token
(refreshing transparently when needed) - the one thing GoogleGmailProvider
depends on from this module (see app/gmail/google_provider.py).

Never stores a Gmail/Google password - only an OAuth access/refresh
token pair, encrypted at rest (see app/core/crypto.py), and never
returned from any method a route handler would serialize into an API
response (see app/gmail/api_schemas.py::GmailStatusResponse, which is
built from ConnectionInfo, not from the ORM row directly).
"""
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from app.browser.manager import BrowserManager
from app.core.config import Settings
from app.core.crypto import TokenCipher
from app.db.repositories import gmail_repository
from app.gmail.exceptions import (
    GmailAuthRequiredError,
    GmailNotConnectedError,
    GmailOAuthStateError,
    GmailUnavailableError,
)
from app.gmail.oauth_client import GoogleOAuthClient
from app.models.gmail_connection import GmailConnection, GmailConnectionStatus

logger = logging.getLogger(__name__)

# Refresh proactively before the token actually expires, so a
# search/get_message call never races an about-to-expire token.
_REFRESH_MARGIN_SECONDS = 60


@dataclass
class ConnectionInfo:
    """Safe, frontend-serializable connection metadata - never a token."""

    status: GmailConnectionStatus
    email_address: str | None
    scopes: list[str]
    last_verified_at: datetime | None
    error_message: str | None


class GmailConnectionService:
    def __init__(
        self,
        settings: Settings,
        oauth_client: GoogleOAuthClient,
        browser_manager: BrowserManager,
        cipher: TokenCipher,
        transport: httpx.BaseTransport | None = None,
    ):
        self._settings = settings
        self._oauth = oauth_client
        self._browser_manager = browser_manager
        self._cipher = cipher
        self._http = httpx.AsyncClient(transport=transport, timeout=10.0)

    async def status(self, db) -> ConnectionInfo:
        connection = await gmail_repository.get_or_create_connection(db)
        return self._to_info(connection)

    async def start_authorization(self, db, scopes: list[str] | None = None) -> str:
        """Generates a CSRF-protection state, persists AUTHORIZING, opens
        the standard Google-hosted consent screen in a dedicated,
        isolated, PERSISTENT NightOwl browser window (never the user's
        normal browser - mirrors the ChatGPT browser provider's
        established pattern), and returns the authorization URL (also
        useful to the API response/tests). The user authenticates with
        Google manually in that window; NightOwl never sees or automates
        that step - see the callback handler for what happens next.

        `scopes` defaults to the read-only Phase 6C connection scope; pass
        an explicit wider list (see start_send_authorization) to request
        additional permission - never expanded silently.
        """
        state = secrets.token_urlsafe(32)
        connection = await gmail_repository.get_or_create_connection(db)
        await gmail_repository.save(
            db, connection, status=GmailConnectionStatus.AUTHORIZING, oauth_state=state, error_message=None
        )

        auth_url = self._oauth.build_authorization_url(state, scopes=scopes)

        context = await self._browser_manager.new_persistent_context(self._settings.gmail_browser_profile_dir)
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto(auth_url, wait_until="domcontentloaded")

        return auth_url

    async def start_send_authorization(self, db) -> str:
        """Phase 6D explicit, separate consent flow for outreach-email
        sending (spec section 17: "Do NOT silently expand permissions").
        Requests the existing read-only scopes PLUS gmail.send together
        (Google requires re-consenting to the full scope set, not just the
        delta) so the resulting connection covers both read and send.
        """
        combined_scopes = list(dict.fromkeys([*self._settings.gmail_scopes, *self._settings.gmail_send_scopes]))
        return await self.start_authorization(db, scopes=combined_scopes)

    def has_send_scope(self, info: "ConnectionInfo") -> bool:
        granted = set(info.scopes)
        return all(scope in granted for scope in self._settings.gmail_send_scopes)

    async def handle_oauth_callback(self, db, code: str, state: str) -> ConnectionInfo:
        connection = await gmail_repository.get_or_create_connection(db)
        if not connection.oauth_state or connection.oauth_state != state:
            await gmail_repository.save(
                db,
                connection,
                status=GmailConnectionStatus.ERROR,
                oauth_state=None,
                error_message="Authorization state mismatch - possible CSRF attempt or a stale/duplicate callback.",
            )
            raise GmailOAuthStateError("OAuth state parameter did not match the pending authorization request.")

        try:
            tokens = await self._oauth.exchange_code(code)
        except GmailAuthRequiredError as exc:
            await gmail_repository.save(
                db,
                connection,
                status=GmailConnectionStatus.AUTH_REQUIRED,
                oauth_state=None,
                error_message=str(exc),
            )
            raise
        except GmailUnavailableError as exc:
            await gmail_repository.save(
                db, connection, status=GmailConnectionStatus.ERROR, oauth_state=None, error_message=str(exc)
            )
            raise

        expires_at = datetime.utcnow() + timedelta(seconds=tokens.expires_in)
        email_address = await self._fetch_email_address(tokens.access_token)

        connection = await gmail_repository.save(
            db,
            connection,
            status=GmailConnectionStatus.CONNECTED,
            email_address=email_address,
            scopes=tokens.scope or " ".join(self._settings.gmail_scopes),
            access_token_encrypted=self._cipher.encrypt(tokens.access_token),
            refresh_token_encrypted=(
                self._cipher.encrypt(tokens.refresh_token) if tokens.refresh_token else connection.refresh_token_encrypted
            ),
            token_expires_at=expires_at,
            oauth_state=None,
            error_message=None,
            last_verified_at=datetime.utcnow(),
        )
        return self._to_info(connection)

    async def disconnect(self, db) -> ConnectionInfo:
        connection = await gmail_repository.get_or_create_connection(db)
        connection = await gmail_repository.save(
            db,
            connection,
            status=GmailConnectionStatus.DISCONNECTED,
            access_token_encrypted=None,
            refresh_token_encrypted=None,
            token_expires_at=None,
            oauth_state=None,
            error_message=None,
        )
        return self._to_info(connection)

    async def test_connection(self, db) -> ConnectionInfo:
        try:
            token = await self.get_valid_access_token(db)
        except (GmailNotConnectedError, GmailAuthRequiredError, GmailUnavailableError) as exc:
            return await self._record_failure(db, exc)

        try:
            await self._fetch_email_address(token)
        except GmailUnavailableError as exc:
            return await self._record_failure(db, exc)

        connection = await gmail_repository.get_or_create_connection(db)
        connection = await gmail_repository.save(
            db, connection, status=GmailConnectionStatus.CONNECTED, last_verified_at=datetime.utcnow()
        )
        return self._to_info(connection)

    async def get_valid_access_token(self, db) -> str:
        connection = await gmail_repository.get_or_create_connection(db)
        if connection.status == GmailConnectionStatus.DISCONNECTED or not connection.access_token_encrypted:
            raise GmailNotConnectedError("Gmail is not connected - connect it from the dashboard first.")

        access_token = self._cipher.decrypt(connection.access_token_encrypted)
        expires_at = connection.token_expires_at
        still_valid = (
            expires_at is not None and expires_at > datetime.utcnow() + timedelta(seconds=_REFRESH_MARGIN_SECONDS)
        )
        if still_valid:
            return access_token

        if not connection.refresh_token_encrypted:
            await gmail_repository.save(
                db,
                connection,
                status=GmailConnectionStatus.AUTH_REQUIRED,
                error_message="Access token expired and no refresh token is available - please reconnect Gmail.",
            )
            raise GmailAuthRequiredError("Gmail access token expired and cannot be refreshed - reconnect required.")

        refresh_token = self._cipher.decrypt(connection.refresh_token_encrypted)
        try:
            tokens = await self._oauth.refresh_access_token(refresh_token)
        except GmailAuthRequiredError as exc:
            await gmail_repository.save(
                db, connection, status=GmailConnectionStatus.AUTH_REQUIRED, error_message=str(exc)
            )
            raise

        new_expires_at = datetime.utcnow() + timedelta(seconds=tokens.expires_in)
        await gmail_repository.save(
            db,
            connection,
            access_token_encrypted=self._cipher.encrypt(tokens.access_token),
            token_expires_at=new_expires_at,
            status=GmailConnectionStatus.CONNECTED,
            error_message=None,
        )
        return tokens.access_token

    async def _record_failure(self, db, exc: Exception) -> ConnectionInfo:
        connection = await gmail_repository.get_or_create_connection(db)
        status = (
            GmailConnectionStatus.AUTH_REQUIRED
            if isinstance(exc, GmailAuthRequiredError)
            else GmailConnectionStatus.DISCONNECTED
            if isinstance(exc, GmailNotConnectedError)
            else GmailConnectionStatus.ERROR
        )
        connection = await gmail_repository.save(db, connection, status=status, error_message=str(exc))
        return self._to_info(connection)

    async def _fetch_email_address(self, access_token: str) -> str | None:
        try:
            response = await self._http.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            return response.json().get("emailAddress")
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Could not verify the Gmail connection: {exc}") from exc

    async def aclose(self) -> None:
        await self._http.aclose()

    def _to_info(self, connection: GmailConnection) -> ConnectionInfo:
        return ConnectionInfo(
            status=connection.status,
            email_address=connection.email_address,
            scopes=(connection.scopes or "").split(),
            last_verified_at=connection.last_verified_at,
            error_message=connection.error_message,
        )
