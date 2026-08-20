"""Exceptions for the Gmail integration (app/gmail/). None of these ever
represent a security bypass attempt - they're all "this needs a human"
or "this legitimately failed" signals."""


class GmailError(Exception):
    """Base class for all Gmail-integration errors."""


class GmailNotConnectedError(GmailError):
    """No Gmail connection exists yet, or it's DISCONNECTED - the user
    must explicitly connect via the dashboard."""


class GmailAuthRequiredError(GmailError):
    """The stored authorization is missing/expired/revoked - Google
    itself requires the user to re-authenticate. Never bypassed;
    surfaces as AUTH_REQUIRED / WAITING_FOR_HUMAN."""


class GmailUnavailableError(GmailError):
    """The Gmail API could not be reached or returned an unexpected
    error - transient/infrastructure, not an auth problem."""


class GmailOAuthStateError(GmailError):
    """The OAuth callback's `state` parameter didn't match the one
    NightOwl generated for this authorization attempt - refused as a
    CSRF-protection measure, never silently accepted."""


class GmailSendNotAuthorizedError(GmailError):
    """The current Gmail connection was authorized with read-only scope
    only - sending requires the separate, explicit send-permission
    consent flow (Phase 6D spec section 17). Never bypassed by silently
    reusing the read-only token to attempt a send."""


class GmailSendFailedError(GmailError):
    """Gmail's API explicitly rejected the send request (invalid
    recipient, quota, etc.) - never converted into a fake SENT status."""
