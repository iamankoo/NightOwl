"""Typed browser-automation exceptions. Every failure mode below must be
raised explicitly rather than swallowed - callers (routes, tests) need to
be able to tell a blocked final submission apart from, say, a navigation
timeout.
"""


class BrowserError(Exception):
    """Base class for all browser-automation errors."""


class InvalidURLError(BrowserError):
    """The supplied URL is malformed or uses a disallowed scheme."""


class NavigationTimeoutError(BrowserError):
    """Navigation to the URL did not complete within the configured timeout."""


class PageTimeoutError(BrowserError):
    """An in-page operation (waiting for an element, etc.) timed out."""


class BrowserLaunchError(BrowserError):
    """The isolated Playwright browser process failed to start."""


class UnsupportedBrowserError(BrowserError):
    """PLAYWRIGHT_BROWSER is not one of chromium/firefox/webkit."""


class SessionNotFoundError(BrowserError):
    """No browser session exists for the given session_id (or it's closed)."""


class FormDetectionError(BrowserError):
    """The page could not be analyzed for form structure."""


class FieldMappingError(BrowserError):
    """A field could not be mapped or resolved to an answer."""


class FileUploadError(BrowserError):
    """A file (e.g. resume) could not be uploaded to a file input."""


class AuthenticationRequiredError(BrowserError):
    """The page appears to require login/authentication NightOwl cannot
    perform automatically in this phase."""


class HumanInterventionRequiredError(BrowserError):
    """The workflow must pause for a human - ambiguous field, unknown
    required question, unsupported widget, etc."""

    def __init__(self, reason: str, field: str | None = None, question: str | None = None):
        self.reason = reason
        self.field = field
        self.question = question
        super().__init__(reason)


class CaptchaDetectedError(BrowserError):
    """A CAPTCHA or bot-verification challenge was detected. NightOwl
    never attempts to solve or bypass these."""


class FinalSubmissionBlockedError(BrowserError):
    """A button was classified as a final submission action (Submit,
    Apply, Send Application, ...) and was deliberately NOT clicked. This
    is Phase 5's most important safety guarantee, not a bug."""
