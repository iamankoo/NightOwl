"""Owns the single, isolated Playwright driver + Browser process for the
whole app. Never attaches to the user's real Chrome/Edge (no
`connect_over_cdp`, no debugging-port hijacking) - it always launches a
fresh, dedicated browser process via `playwright.<browser>.launch(...)`.

Individual browser sessions each get their own BrowserContext (and single
Page within it), which gives real isolation (separate cookies/storage)
between sessions without paying the cost of a new browser process per
session.
"""
import logging

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from app.browser.exceptions import BrowserLaunchError, UnsupportedBrowserError
from app.core.config import Settings

logger = logging.getLogger(__name__)

_SUPPORTED_BROWSERS = {"chromium", "firefox", "webkit"}


class BrowserManager:
    """Lazily starts Playwright + the browser process on first use, and
    tears both down on shutdown. One instance is shared app-wide (see
    app/api/deps.py); it does not itself track sessions - that's
    BrowserService's job."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        # Persistent contexts (see new_persistent_context), keyed by
        # profile directory - separate from the shared ephemeral _browser
        # above. Used for sites requiring a manual login that must
        # survive restarts (e.g. Google/Gmail - see Phase 5.5 spec).
        self._persistent_contexts: dict[str, BrowserContext] = {}

    async def _ensure_playwright(self) -> Playwright:
        if self._playwright is None:
            self._playwright = await async_playwright().start()
        return self._playwright

    def _resolve_browser_type(self, playwright: Playwright):
        browser_name = self._settings.playwright_browser
        if browser_name not in _SUPPORTED_BROWSERS:
            raise UnsupportedBrowserError(
                f"PLAYWRIGHT_BROWSER={browser_name!r} is not one of {sorted(_SUPPORTED_BROWSERS)}"
            )
        return browser_name, getattr(playwright, browser_name)

    async def _ensure_browser(self) -> Browser:
        if self._browser is not None and self._browser.is_connected():
            return self._browser

        try:
            playwright = await self._ensure_playwright()
            _, browser_type = self._resolve_browser_type(playwright)
            self._browser = await browser_type.launch(headless=self._settings.playwright_headless)
        except UnsupportedBrowserError:
            raise
        except Exception as exc:  # pragma: no cover - depends on local env
            raise BrowserLaunchError(f"Failed to launch {self._settings.playwright_browser}: {exc}") from exc

        logger.info(
            "browser_manager.launched",
            extra={"browser": self._settings.playwright_browser, "headless": self._settings.playwright_headless},
        )
        return self._browser

    async def new_page(self) -> tuple[BrowserContext, Page]:
        """Create a fresh, isolated context+page for one browser session."""
        browser = await self._ensure_browser()
        context = await browser.new_context()
        page = await context.new_page()
        page.set_default_timeout(self._settings.playwright_timeout_ms)
        page.set_default_navigation_timeout(self._settings.playwright_navigation_timeout_ms)
        return context, page

    async def close_context(self, context: BrowserContext) -> None:
        await context.close()

    async def new_persistent_context(self, profile_dir: str) -> BrowserContext:
        """Launches (or reuses) ONE persistent context backed by
        `profile_dir` - for sites requiring a manual login that should
        survive restarts (e.g. Google/Gmail; see the Phase 5.5 spec).
        Separate from the ephemeral, per-job-application contexts
        new_page() creates - a manual login here persists on disk exactly
        like ChatGPTBrowserSession's dedicated profile
        (app/agents/providers/chatgpt_session.py) does, and for the same
        reason. Reuses an already-open context for the same profile_dir
        rather than relaunching (Chromium locks a user-data-dir to one
        running process at a time)."""
        existing = self._persistent_contexts.get(profile_dir)
        if existing is not None:
            return existing

        playwright = await self._ensure_playwright()
        _, browser_type = self._resolve_browser_type(playwright)
        try:
            context = await browser_type.launch_persistent_context(
                profile_dir, headless=self._settings.playwright_headless
            )
        except Exception as exc:
            raise BrowserLaunchError(
                f"Failed to launch persistent context at {profile_dir!r}: {exc}"
            ) from exc

        self._persistent_contexts[profile_dir] = context
        logger.info("browser_manager.persistent_context_opened", extra={"profile_dir": profile_dir})
        return context

    async def close_persistent_context(self, profile_dir: str) -> None:
        context = self._persistent_contexts.pop(profile_dir, None)
        if context is not None:
            await context.close()
            logger.info("browser_manager.persistent_context_closed", extra={"profile_dir": profile_dir})

    async def shutdown(self) -> None:
        """Stop the shared browser process, any open persistent contexts,
        and the Playwright driver. Only ever affects NightOwl's own
        isolated browser(s) - never the user's normal browser, which
        Playwright has no handle to."""
        for profile_dir in list(self._persistent_contexts):
            await self.close_persistent_context(profile_dir)
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        logger.info("browser_manager.shutdown")
