"""Gmail connection HTTP routes - all connection-lifecycle logic lives in
GmailConnectionService, never here. /oauth/callback is the redirect_uri
Google itself calls (from inside the dedicated NightOwl browser window
the user authenticated in - see GmailConnectionService.start_authorization),
so it renders a small HTML confirmation page rather than JSON.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_gmail_connection_service
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.gmail.api_schemas import GmailConnectResponse, GmailStatusResponse
from app.gmail.connection_service import GmailConnectionService
from app.gmail.exceptions import (
    GmailAuthRequiredError,
    GmailOAuthStateError,
    GmailUnavailableError,
)
from app.models.gmail_connection import GmailConnectionStatus

router = APIRouter(prefix="/gmail", tags=["gmail"])


def _page(title: str, message: str) -> str:
    return (
        f"<!doctype html><html><head><title>{title}</title></head>"
        f'<body style="font-family: sans-serif; text-align: center; padding: 4rem;">'
        f"<h2>{title}</h2><p>{message}</p><p>You can close this window.</p></body></html>"
    )


@router.get("/status", response_model=GmailStatusResponse)
async def gmail_status(
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
) -> GmailStatusResponse:
    info = await service.status(db)
    return GmailStatusResponse.from_info(info, send_authorized=service.has_send_scope(info))


@router.post("/authorize-send", response_model=GmailConnectResponse)
async def gmail_authorize_send(
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
    settings: Settings = Depends(get_settings),
) -> GmailConnectResponse:
    """Phase 6D - separate, explicit consent step before NightOwl may send
    outreach email through this Gmail connection (spec section 17). Never
    invoked implicitly by /outreach/send."""
    if not settings.gmail_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Gmail integration is disabled - set GMAIL_ENABLED=true in .env to enable it.",
        )
    auth_url = await service.start_send_authorization(db)
    return GmailConnectResponse(authorization_url=auth_url, status=GmailConnectionStatus.AUTHORIZING)


@router.post("/connect", response_model=GmailConnectResponse)
async def gmail_connect(
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
    settings: Settings = Depends(get_settings),
) -> GmailConnectResponse:
    if not settings.gmail_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Gmail integration is disabled - set GMAIL_ENABLED=true in .env to enable it.",
        )
    auth_url = await service.start_authorization(db)
    return GmailConnectResponse(authorization_url=auth_url, status=GmailConnectionStatus.AUTHORIZING)


@router.post("/disconnect", response_model=GmailStatusResponse)
async def gmail_disconnect(
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
) -> GmailStatusResponse:
    info = await service.disconnect(db)
    return GmailStatusResponse.from_info(info, send_authorized=service.has_send_scope(info))


@router.post("/test-connection", response_model=GmailStatusResponse)
async def gmail_test_connection(
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
) -> GmailStatusResponse:
    info = await service.test_connection(db)
    return GmailStatusResponse.from_info(info, send_authorized=service.has_send_scope(info))


@router.get("/oauth/callback", response_class=HTMLResponse)
async def gmail_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: GmailConnectionService = Depends(get_gmail_connection_service),
) -> HTMLResponse:
    if error:
        return HTMLResponse(
            _page("Gmail connection cancelled", f"Google reported: {error}. NightOwl did not receive access.")
        )
    if not code or not state:
        return HTMLResponse(_page("Gmail connection failed", "Missing authorization code or state."), status_code=400)

    try:
        await service.handle_oauth_callback(db, code, state)
    except GmailOAuthStateError:
        return HTMLResponse(
            _page("Gmail connection failed", "The authorization request could not be verified. Please try again."),
            status_code=400,
        )
    except GmailAuthRequiredError as exc:
        return HTMLResponse(_page("Gmail connection failed", str(exc)), status_code=400)
    except GmailUnavailableError as exc:
        return HTMLResponse(_page("Gmail connection failed", str(exc)), status_code=502)

    return HTMLResponse(_page("Gmail connected", "NightOwl is now connected to your Gmail account."))
