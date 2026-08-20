"""Exceptions specific to driving ChatGPT's web UI through NightOwl's
dedicated Playwright session. Kept separate from app.agents.exceptions
(which is Ollama/HTTP-API-specific) since these failure modes belong to a
browser-automation backend, not an HTTP API. Never used to signal
"invent an answer anyway" - always converted, by
chatgpt_browser_provider.py, into a human-review draft.
"""


class ChatGPTProviderError(Exception):
    """Base class for all ChatGPT-browser-provider errors."""


class ChatGPTAuthenticationRequiredError(ChatGPTProviderError):
    """NightOwl's dedicated ChatGPT browser session is not signed in.
    NightOwl never automates ChatGPT's login, CAPTCHA, or MFA - a human
    must sign in manually in that dedicated browser window."""


class ChatGPTUnavailableError(ChatGPTProviderError):
    """chatgpt.com could not be reached, timed out, or is showing an
    error/rate-limit page."""


class ChatGPTExtractionError(ChatGPTProviderError):
    """A response was received but could not be reliably read from the
    page (unexpected DOM, empty response, composer/response element not
    found)."""
