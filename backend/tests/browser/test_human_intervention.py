"""Scenarios 20-21: CAPTCHA and authentication-page detection both pause
the session (WAITING_FOR_CAPTCHA / WAITING_FOR_AUTH respectively) rather
than attempting to proceed, solve, or bypass anything."""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import SessionStatus
from app.core.config import get_settings
from tests.browser.conftest import make_field_mapper, refusing_handler


def _service(browser_manager, page_inspector, form_detector, form_filler) -> BrowserService:
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        make_field_mapper(refusing_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )


async def test_captcha_page_pauses_for_human_intervention(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/captcha_page.html")

    assert session.status == SessionStatus.WAITING_FOR_CAPTCHA
    assert any("CAPTCHA" in e.reason for e in session.intervention_events)

    await service.close(session.session_id)


async def test_login_page_pauses_for_human_intervention(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/login_page.html")

    assert session.status == SessionStatus.WAITING_FOR_AUTH
    assert any("authentication" in e.reason.lower() for e in session.intervention_events)

    await service.close(session.session_id)


async def test_ordinary_application_page_does_not_falsely_trigger_intervention(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")

    assert session.status == SessionStatus.READY
    assert session.intervention_events == []

    await service.close(session.session_id)


async def test_resume_after_human_stays_paused_while_captcha_still_present(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/captcha_page.html")
    assert session.status == SessionStatus.WAITING_FOR_CAPTCHA

    # The fixture page never resolves its own CAPTCHA - a resume check
    # must never optimistically continue just because the user asked.
    resumed = await service.resume_after_human(session.session_id)
    assert resumed.status == SessionStatus.WAITING_FOR_CAPTCHA
    assert resumed.last_resume_check_passed is False

    await service.close(session.session_id)


async def test_resume_after_human_returns_to_ready_once_blocker_is_gone(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/captcha_page.html")
    assert session.status == SessionStatus.WAITING_FOR_CAPTCHA

    # Simulate the human having solved it by navigating the same page to
    # an ordinary page - resume_after_human must re-check live, not trust
    # a flag.
    await session.page.goto(f"{fixture_server_url}/application_form.html", wait_until="domcontentloaded")
    resumed = await service.resume_after_human(session.session_id)
    assert resumed.status == SessionStatus.READY
    assert resumed.last_resume_check_passed is True

    await service.close(session.session_id)
