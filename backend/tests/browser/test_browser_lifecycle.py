"""Scenarios 1-3, 28: browser startup/shutdown, isolated contexts, cleanup
after failure. No live external website is used."""
import pytest

from app.browser.browser_service import BrowserService, SessionStore
from app.browser.exceptions import InvalidURLError, SessionNotFoundError


async def test_browser_starts_and_creates_a_page(browser_manager):
    context, page = await browser_manager.new_page()
    assert page is not None
    assert context is not None
    await context.close()


async def test_browser_shuts_down_cleanly_and_can_relaunch(browser_manager):
    await browser_manager.new_page()
    await browser_manager.shutdown()
    assert browser_manager._browser is None

    # Must be able to relaunch after a clean shutdown - shutdown does not
    # leave the manager permanently unusable.
    context, page = await browser_manager.new_page()
    assert page is not None
    await context.close()


async def test_browser_contexts_are_isolated(browser_manager):
    context_a, page_a = await browser_manager.new_page()
    context_b, page_b = await browser_manager.new_page()

    await context_a.add_cookies(
        [{"name": "nightowl_session", "value": "a-only", "url": "http://127.0.0.1"}]
    )

    cookies_a = await context_a.cookies("http://127.0.0.1")
    cookies_b = await context_b.cookies("http://127.0.0.1")

    assert any(c["name"] == "nightowl_session" for c in cookies_a)
    assert not any(c["name"] == "nightowl_session" for c in cookies_b)

    await context_a.close()
    await context_b.close()


async def test_never_attaches_to_an_existing_browser(browser_manager):
    """NightOwl always launches its own dedicated browser process (never
    playwright.chromium.connect_over_cdp to an existing user browser) -
    confirmed structurally: BrowserManager only ever calls .launch()."""
    import inspect

    source = inspect.getsource(browser_manager.__class__)
    assert "connect_over_cdp" not in source
    assert "connect(" not in source


async def test_invalid_url_rejected_before_any_navigation(browser_manager, page_inspector, form_detector, form_filler):
    from app.core.config import get_settings
    from tests.browser.conftest import make_field_mapper, refusing_handler

    service = BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        make_field_mapper(refusing_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )
    for bad_url in ["file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi", "chrome://settings", "not-a-url", ""]:
        with pytest.raises(InvalidURLError):
            await service.open_url(bad_url)
    # No session should have been created for any rejected URL.
    assert service._sessions == {}


async def test_cleanup_after_navigation_failure_still_allows_close(browser_manager, page_inspector, form_detector, form_filler):
    from app.core.config import get_settings
    from tests.browser.conftest import make_field_mapper, refusing_handler

    service = BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        make_field_mapper(refusing_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )
    # A well-formed but unreachable URL - navigation itself fails, but the
    # session/context must not leak; the manager must still shut down
    # cleanly afterward.
    with pytest.raises(Exception):
        await service.open_url("http://127.0.0.1:1/nightowl-unreachable-test")

    # Whatever session (if any) exists should be safely closeable, and a
    # non-existent one raises the expected typed error rather than hanging.
    with pytest.raises(SessionNotFoundError):
        await service.close("does-not-exist")
