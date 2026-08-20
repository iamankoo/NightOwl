"""Phase 5.5 persistent-authentication tests: a dedicated (not the user's
normal Chrome/Edge) PERSISTENT browser profile can be reused across
sessions so a manual login (e.g. Google/Gmail) survives, and an existing
authenticated session is used automatically rather than re-prompting.

Each test explicitly closes the underlying persistent Chromium context
(browser_manager.close_persistent_context) before its temp profile
directory is removed - BrowserService.close() deliberately leaves a
persistent context running (that is the point: the login must survive),
so on Windows the temp directory's own cleanup would otherwise race
against Chromium still holding the profile's files open.
"""
import tempfile

from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import SessionStatus
from app.core.config import get_settings
from tests.browser.conftest import human_review_handler, make_field_mapper


def _service(browser_manager, page_inspector, form_detector, form_filler) -> BrowserService:
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        make_field_mapper(human_review_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )


async def test_persistent_profile_session_is_not_ephemeral(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    with tempfile.TemporaryDirectory() as profile_dir:
        service = _service(browser_manager, page_inspector, form_detector, form_filler)
        session = await service.open_url(
            f"{fixture_server_url}/application_form.html", persistent_profile_dir=profile_dir
        )
        assert session.persistent_profile_dir == profile_dir
        await service.close(session.session_id)
        await browser_manager.close_persistent_context(profile_dir)


async def test_closing_a_persistent_session_leaves_the_context_open_for_reuse(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    """Closing a persistent-profile session must not tear down the
    underlying browser context (that would defeat the point - a manual
    login should still be there next time), unlike an ephemeral session
    whose context IS closed."""
    with tempfile.TemporaryDirectory() as profile_dir:
        service = _service(browser_manager, page_inspector, form_detector, form_filler)
        session_1 = await service.open_url(
            f"{fixture_server_url}/application_form.html", persistent_profile_dir=profile_dir
        )
        await service.close(session_1.session_id)

        # Reusing the same profile_dir must succeed (the persistent
        # context is still alive) rather than fail/relaunch.
        session_2 = await service.open_url(
            f"{fixture_server_url}/application_form.html", persistent_profile_dir=profile_dir
        )
        assert session_2.status == SessionStatus.READY
        await service.close(session_2.session_id)
        await browser_manager.close_persistent_context(profile_dir)


async def test_ephemeral_session_context_is_actually_closed(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    context = session.context
    await service.close(session.session_id)

    closed = False
    try:
        await context.new_page()
    except Exception:
        closed = True
    assert closed is True


async def test_authentication_page_in_a_persistent_session_still_pauses(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    """A persistent profile does not bypass authentication detection -
    NightOwl still pauses for a human on a login page even there; it just
    means the human's login, once completed, is remembered next time."""
    with tempfile.TemporaryDirectory() as profile_dir:
        service = _service(browser_manager, page_inspector, form_detector, form_filler)
        session = await service.open_url(
            f"{fixture_server_url}/login_page.html", persistent_profile_dir=profile_dir
        )
        assert session.status == SessionStatus.WAITING_FOR_AUTH
        await service.close(session.session_id)
        await browser_manager.close_persistent_context(profile_dir)
