"""Owns NightOwl's single, dedicated, PERSISTENT Playwright browser
context for chatgpt.com.

Deliberately separate from app/browser/manager.py's BrowserManager: that
one launches a fresh, ephemeral BrowserContext per job-application
session (correct for automating throwaway application-form sessions).
This one launches exactly ONE PERSISTENT context, via
`launch_persistent_context()` backed by an on-disk profile directory, so
a manual ChatGPT login survives across NightOwl restarts. The whole point
is that a human signs in once, by hand, in this dedicated window -
NightOwl never touches ChatGPT credentials, never automates the login,
and never attempts to solve a CAPTCHA or MFA challenge there.

Still fully isolated from the user's normal Chrome/Edge: this is
NightOwl's own dedicated Chromium profile directory, not the user's real
browser profile, and nothing here ever attaches to an existing browser
via connect_over_cdp or otherwise touches the user's normal tabs.
"""
import asyncio
import logging

from playwright.async_api import BrowserContext, Locator, Page, async_playwright

from app.agents.providers.exceptions import (
    ChatGPTAuthenticationRequiredError,
    ChatGPTExtractionError,
    ChatGPTUnavailableError,
)
from app.core.config import Settings

logger = logging.getLogger(__name__)

_CHATGPT_URL = "https://chatgpt.com/"

# Best-effort, deliberately over-tried: chatgpt.com's DOM changes over
# time and there is no live account available in this environment to
# verify selectors against. If none of these match, that is treated as
# "ChatGPT's UI could not be reliably read" (ChatGPTExtractionError) -
# never as license to guess or fall back to something else.
_PROMPT_SELECTORS = [
    "#prompt-textarea",
    "textarea[data-testid='prompt-textarea']",
    "div[contenteditable='true']",
]
_SEND_BUTTON_SELECTORS = [
    "button[data-testid='send-button']",
    "button[aria-label='Send prompt']",
]
_RESPONSE_SELECTOR = "div[data-message-author-role='assistant']"
_LOGIN_SELECTORS = ["text=Log in", "text=Sign up", "[data-testid='login-button']"]


class ChatGPTBrowserSession:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._playwright = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        # Serializes concurrent asks - one dedicated browser tab, one
        # conversation at a time, never juggled across parallel requests.
        self._lock = asyncio.Lock()

    async def _ensure_page(self) -> Page:
        if self._context is None:
            self._playwright = await async_playwright().start()
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=self._settings.chatgpt_browser_profile_dir,
                headless=self._settings.chatgpt_browser_headless,
            )
            self._page = (
                self._context.pages[0] if self._context.pages else await self._context.new_page()
            )
        assert self._page is not None
        return self._page

    async def _find_first_visible(self, page: Page, selectors: list[str]) -> Locator | None:
        for selector in selectors:
            locator = page.locator(selector).first
            try:
                if await locator.is_visible(timeout=1000):
                    return locator
            except Exception:
                continue
        return None

    async def _is_logged_out(self, page: Page) -> bool:
        return await self._find_first_visible(page, _LOGIN_SELECTORS) is not None

    async def ask(self, prompt: str) -> str:
        """Types `prompt` into ChatGPT's composer, submits it, and returns
        the assistant's reply text. Never solves a login/CAPTCHA - raises
        ChatGPTAuthenticationRequiredError instead if the dedicated
        session isn't signed in."""
        async with self._lock:
            try:
                page = await self._ensure_page()
                await page.goto(
                    _CHATGPT_URL,
                    wait_until="domcontentloaded",
                    timeout=self._settings.chatgpt_navigation_timeout_ms,
                )
            except Exception as exc:
                raise ChatGPTUnavailableError(f"Could not reach ChatGPT: {exc}") from exc

            if await self._is_logged_out(page):
                raise ChatGPTAuthenticationRequiredError(
                    "NightOwl's dedicated ChatGPT browser session is not signed in. Open it "
                    "manually and log in there - NightOwl never automates this login."
                )

            composer = await self._find_first_visible(page, _PROMPT_SELECTORS)
            if composer is None:
                raise ChatGPTExtractionError("Could not find ChatGPT's prompt composer on the page.")

            try:
                await composer.click()
                await composer.fill(prompt)
                send_button = await self._find_first_visible(page, _SEND_BUTTON_SELECTORS)
                if send_button is not None:
                    await send_button.click()
                else:
                    await composer.press("Enter")

                response_locator = page.locator(_RESPONSE_SELECTOR).last
                await response_locator.wait_for(
                    state="visible", timeout=self._settings.chatgpt_response_timeout_ms
                )
                # Give a streamed response a moment to settle rather than
                # reading it mid-stream.
                await page.wait_for_timeout(500)
                text = await response_locator.inner_text()
            except (ChatGPTAuthenticationRequiredError, ChatGPTUnavailableError):
                raise
            except Exception as exc:
                raise ChatGPTExtractionError(f"Could not read ChatGPT's response: {exc}") from exc

        if not text or not text.strip():
            raise ChatGPTExtractionError("ChatGPT returned an empty response.")
        return text.strip()

    async def shutdown(self) -> None:
        if self._context is not None:
            await self._context.close()
            self._context = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        logger.info("chatgpt_session.shutdown")
