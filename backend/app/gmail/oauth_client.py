"""Legitimate Google OAuth 2.0 authorization-code flow - no password
automation, no cookie copying, no CAPTCHA/MFA bypass. NightOwl only ever
builds the standard Google-hosted authorization URL (the user
authenticates ON Google's own page, in a dedicated NightOwl browser
window - see app/gmail/connection_service.py) and exchanges the resulting
authorization code for tokens via Google's token endpoint, exactly as
Google's own "installed app" OAuth documentation describes.
"""
from urllib.parse import urlencode

import httpx

from app.core.config import Settings
from app.gmail.dto import TokenResponse
from app.gmail.exceptions import GmailAuthRequiredError, GmailUnavailableError

_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"


class GoogleOAuthClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None, timeout: float = 15.0):
        self._settings = settings
        self._http = httpx.AsyncClient(transport=transport, timeout=timeout)

    def build_authorization_url(self, state: str, scopes: list[str] | None = None) -> str:
        # scopes defaults to the read-only Phase 6C connection scope;
        # Phase 6D's send-permission flow passes an explicit, wider scope
        # list (read scopes + gmail.send) - never silently upgraded
        # without the caller asking for it. See
        # GmailConnectionService.start_send_authorization.
        params = {
            "client_id": self._settings.gmail_client_id,
            "redirect_uri": self._settings.gmail_redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes if scopes is not None else self._settings.gmail_scopes),
            "access_type": "offline",  # required to receive a refresh_token
            "prompt": "consent",
            "state": state,
        }
        return f"{_AUTH_ENDPOINT}?{urlencode(params)}"

    async def exchange_code(self, code: str) -> TokenResponse:
        return await self._token_request(
            {
                "code": code,
                "client_id": self._settings.gmail_client_id,
                "client_secret": self._settings.gmail_client_secret,
                "redirect_uri": self._settings.gmail_redirect_uri,
                "grant_type": "authorization_code",
            }
        )

    async def refresh_access_token(self, refresh_token: str) -> TokenResponse:
        return await self._token_request(
            {
                "refresh_token": refresh_token,
                "client_id": self._settings.gmail_client_id,
                "client_secret": self._settings.gmail_client_secret,
                "grant_type": "refresh_token",
            }
        )

    async def _token_request(self, data: dict) -> TokenResponse:
        try:
            response = await self._http.post(_TOKEN_ENDPOINT, data=data)
        except httpx.HTTPError as exc:
            raise GmailUnavailableError(f"Could not reach Google's token endpoint: {exc}") from exc

        if response.status_code in (400, 401):
            # invalid_grant (expired/revoked code or refresh token) is the
            # standard OAuth signal that the user must re-authenticate -
            # never treated as a bypassable error.
            raise GmailAuthRequiredError(
                f"Google rejected the authorization request (status {response.status_code}): {response.text}"
            )
        if response.status_code >= 400:
            raise GmailUnavailableError(f"Google token endpoint returned {response.status_code}: {response.text}")

        payload = response.json()
        return TokenResponse(
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token"),
            expires_in=payload.get("expires_in", 3600),
            scope=payload.get("scope", ""),
        )

    async def aclose(self) -> None:
        await self._http.aclose()
