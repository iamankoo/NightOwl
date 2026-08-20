"""Dev/testing HTTP routes for the browser automation engine. No
Playwright code lives here - every call is delegated to BrowserService
(see app/browser/browser_service.py). These are local development
endpoints, not a public/production browser-control API - see the
security notes in app/browser/exceptions.py and the project README.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_browser_service, get_storage
from app.browser.browser_service import BrowserService
from app.browser.exceptions import InvalidURLError, SessionNotFoundError
from app.browser.schemas import (
    AdvancePageRequest,
    AnalyzeFormResponse,
    BrowserStatusResponse,
    FieldSchema,
    FillRequest,
    FillResponse,
    HumanInterventionSchema,
    OpenBrowserRequest,
    PageInfo,
    SessionAction,
    SessionInfo,
    SubmitResponse,
)
from app.core.config import get_settings
from app.db.session import get_db
from app.services.storage import StorageBackend

router = APIRouter(prefix="/browser", tags=["browser"])


@router.post("/open", response_model=PageInfo, status_code=status.HTTP_201_CREATED)
async def open_browser(
    payload: OpenBrowserRequest,
    service: BrowserService = Depends(get_browser_service),
) -> PageInfo:
    try:
        session = await service.open_url(payload.url)
    except InvalidURLError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return PageInfo(
        session=SessionInfo.from_session(session),
        visible_text_excerpt="",
        likely_form_present=False,
        likely_authentication_page=bool(session.intervention_events),
        likely_captcha_present=False,
    )


@router.post("/inspect", response_model=PageInfo)
async def inspect_page(
    payload: SessionAction,
    service: BrowserService = Depends(get_browser_service),
) -> PageInfo:
    try:
        session, text_excerpt, form_present, auth, captcha = await service.inspect(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return PageInfo(
        session=SessionInfo.from_session(session),
        visible_text_excerpt=text_excerpt,
        likely_form_present=form_present,
        likely_authentication_page=auth,
        likely_captcha_present=captcha,
    )


@router.post("/analyze-form", response_model=AnalyzeFormResponse)
async def analyze_form(
    payload: SessionAction,
    service: BrowserService = Depends(get_browser_service),
) -> AnalyzeFormResponse:
    try:
        session, fields, confidence = await service.analyze_form(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    field_schemas = [FieldSchema.from_field(f) for f in fields]
    return AnalyzeFormResponse(
        session=SessionInfo.from_session(session),
        fields=[f for f in field_schemas if f.element_type not in ("button", "link")],
        navigation_buttons=[
            f for f in field_schemas if f.button_role in ("navigation_next", "navigation_back")
        ],
        final_submission_buttons=[f for f in field_schemas if f.button_role == "final_submission"],
        form_confidence=confidence,
        intervention_events=[HumanInterventionSchema.from_event(e) for e in session.intervention_events],
    )


@router.post("/fill", response_model=FillResponse)
async def fill_form(
    payload: FillRequest,
    service: BrowserService = Depends(get_browser_service),
    db: AsyncSession = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> FillResponse:
    try:
        session, filled, skipped = await service.fill(
            db, storage, payload.session_id, payload.resume_id, payload.job_description
        )
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return FillResponse(
        session=SessionInfo.from_session(session),
        filled=[FieldSchema.from_field(f) for f in filled],
        skipped=[FieldSchema.from_field(f) for f in skipped],
        intervention_events=[HumanInterventionSchema.from_event(e) for e in session.intervention_events],
        final_submission_blocked=False,
    )


@router.post("/advance-page", response_model=PageInfo)
async def advance_page(
    payload: AdvancePageRequest,
    service: BrowserService = Depends(get_browser_service),
) -> PageInfo:
    try:
        session = await service.advance_page(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return PageInfo(
        session=SessionInfo.from_session(session),
        visible_text_excerpt="",
        likely_form_present=False,
        likely_authentication_page=bool(session.intervention_events),
        likely_captcha_present=False,
    )


@router.post("/resume", response_model=PageInfo)
async def resume_after_human(
    payload: SessionAction,
    service: BrowserService = Depends(get_browser_service),
) -> PageInfo:
    """Re-checks CAPTCHA/authentication state after the user reports
    having completed it manually in the dedicated NightOwl browser
    window - never trusts that report alone, always re-verifies live."""
    try:
        session = await service.resume_after_human(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return PageInfo(
        session=SessionInfo.from_session(session),
        visible_text_excerpt="",
        likely_form_present=False,
        likely_authentication_page=session.status.value == "waiting_for_auth",
        likely_captcha_present=session.status.value == "waiting_for_captcha",
    )


@router.post("/submit", response_model=SubmitResponse)
async def submit_application(
    payload: SessionAction,
    service: BrowserService = Depends(get_browser_service),
) -> SubmitResponse:
    """AUTO_SUBMIT=false (default): returns passed=False with an
    explanatory reason and never clicks anything - final submission stays
    manual. AUTO_SUBMIT=true: runs the full pre-submission checklist and
    only clicks if every check passes; a click with no confirmation
    signal comes back as submitted=True, confirmed=False
    (SUBMISSION_UNCONFIRMED) rather than a false success."""
    try:
        session, check_result, submission_result = await service.submit(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return SubmitResponse.build(session, check_result, submission_result)


@router.get("/status", response_model=BrowserStatusResponse)
async def browser_status() -> BrowserStatusResponse:
    """Cheap, synchronous config snapshot for the dashboard - never
    launches a browser just to report status."""
    settings = get_settings()
    return BrowserStatusResponse(
        safe_mode=settings.playwright_safe_mode,
        auto_submit=settings.auto_submit,
        ai_provider=settings.ai_provider,
    )


@router.post("/close", response_model=SessionInfo)
async def close_browser(
    payload: SessionAction,
    service: BrowserService = Depends(get_browser_service),
) -> SessionInfo:
    try:
        await service.close(payload.session_id)
        session = service.get_session_info(payload.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return SessionInfo.from_session(session)
