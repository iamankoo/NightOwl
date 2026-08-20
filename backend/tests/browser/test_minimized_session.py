"""Phase 7D section 9 - verifies automation does not depend on the
browser window being focused/visible/restored ("minimized").

Playwright drives Chromium over the Chrome DevTools Protocol (CDP), not
through OS-level window-manager events - there is no code path anywhere
in app/browser/ that reads window-focus/visibility state before acting,
so this is inherently already true. This test proves it empirically
rather than merely asserting it by inspection: it sends a REAL CDP
`Browser.setWindowBounds(windowState="minimized")` command (the same
command a real window manager issues) to the actual Chromium window
NightOwl's own browser process owns, then continues driving the SAME
session - filling fields, navigating to a second page - while the
window remains in that minimized state, then restores it and confirms
the session is still the same one throughout.
"""
import pytest

import httpx

from app.agents.clients.ollama_client import OllamaClient
from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.page_inspector import PageInspector


def refusing_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError("Ollama should not be called for this deterministic-only test")


async def _get_window_id(cdp_session) -> int | None:
    try:
        result = await cdp_session.send("Browser.getWindowForTarget")
        return result["windowId"]
    except Exception:
        return None


async def test_playwright_operations_continue_while_window_is_minimized(
    browser_manager, fixture_server_url
):
    context, page = await browser_manager.new_page()
    try:
        await page.goto(f"{fixture_server_url}/application_form.html", wait_until="domcontentloaded")

        cdp_session = await context.new_cdp_session(page)
        window_id = await _get_window_id(cdp_session)
        if window_id is None:
            pytest.skip(
                "This Chromium/CDP build does not expose a window handle for the "
                "current session (e.g. some headless configurations) - true OS-level "
                "minimize cannot be verified here. Playwright drives the browser over "
                "CDP rather than OS window events, so no code in app/browser/ depends "
                "on window focus/visibility regardless - see the module docstring."
            )

        # The real, OS-level minimize command - same one a window manager issues.
        await cdp_session.send(
            "Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "minimized"}}
        )
        state = await cdp_session.send("Browser.getWindowBounds", {"windowId": window_id})
        assert state["bounds"]["windowState"] == "minimized"

        # Automation continues: fill fields, navigate to page 2, fill more -
        # all while the window is still minimized.
        await page.fill("#first_name", "Aniket")
        await page.fill("#last_name", "Raj")
        await page.fill("#email", "sm.aniketraj@gmail.com")
        assert await page.input_value("#first_name") == "Aniket"

        await page.click("#next_btn")
        await page.wait_for_load_state("domcontentloaded")
        assert "application_form_page2.html" in page.url

        state_still_minimized = await cdp_session.send("Browser.getWindowBounds", {"windowId": window_id})
        assert state_still_minimized["bounds"]["windowState"] == "minimized"

        # Restore ("un-minimize") and confirm it's still the SAME session/page -
        # never closed and reopened as a recovery mechanism.
        await cdp_session.send(
            "Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "normal"}}
        )
        restored = await cdp_session.send("Browser.getWindowBounds", {"windowId": window_id})
        assert restored["bounds"]["windowState"] == "normal"
        assert page.url.endswith("application_form_page2.html")
        assert not page.is_closed()
    finally:
        await browser_manager.close_context(context)


async def test_browser_service_session_survives_minimize_and_navigation(
    browser_manager, browser_settings, fixture_server_url
):
    """Same guarantee, exercised through the real orchestration layer
    (BrowserService) rather than raw Playwright - the actual session_id
    NightOwl's JobProcessor tracks must remain valid and pointed at the
    SAME underlying page throughout."""
    client = OllamaClient(base_url="http://fake-ollama:11434", model="test-model", transport=httpx.MockTransport(refusing_handler))
    answerer = QuestionAnswerer(OllamaAnswerProvider(client), JobAnalyzer(client))
    service = BrowserService(
        browser_manager, PageInspector(), FormDetector(), FieldMapper(answerer), FormFiller(),
        SessionStore(), browser_settings,
    )

    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    session_id = session.session_id

    page = service.get_page(session_id)
    cdp_session = await page.context.new_cdp_session(page)
    window_id = await _get_window_id(cdp_session)
    if window_id is None:
        await service.close(session_id)
        pytest.skip("This Chromium/CDP build does not expose a window handle in this environment.")

    await cdp_session.send("Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "minimized"}})

    await service.navigate(session_id, f"{fixture_server_url}/application_form_page2.html")
    info = service.get_session_info(session_id)
    assert info.session_id == session_id  # same session, not closed/reopened
    assert "application_form_page2.html" in info.current_url

    await cdp_session.send("Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "normal"}})
    await service.close(session_id)
