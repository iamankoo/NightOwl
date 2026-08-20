"""Exceptions for the WhatsApp integration (app/whatsapp/). None of these
represent a security bypass attempt - they're all "this needs a human" or
"this legitimately failed" signals, mirroring app/gmail/exceptions.py.
"""


class WhatsAppError(Exception):
    """Base class for all WhatsApp-integration errors."""


class WhatsAppUnavailableError(WhatsAppError):
    """The local whatsapp-service (Node/Baileys) could not be reached -
    transient/infrastructure, not an auth problem. Never silently
    swallowed - see app/whatsapp/notification_service.py."""


class WhatsAppNotConnectedError(WhatsAppError):
    """The dedicated WhatsApp account isn't currently connected - the user
    must connect (and, if needed, scan the QR) from the /whatsapp
    dashboard first."""


class WhatsAppSendFailedError(WhatsAppError):
    """The provider explicitly rejected the send - never converted into a
    fake SENT status."""


class WhatsAppRecipientNotAllowedError(WhatsAppError):
    """Raised if a `to` other than the configured notification number is
    ever attempted - should be structurally unreachable (nothing in this
    codebase constructs a send with any other recipient), kept as a
    defense-in-depth safety net. See the Phase 6E "strict recipient
    allowlist" requirement."""


class WhatsAppConfigurationError(WhatsAppError):
    """The configured WHATSAPP_NOTIFICATION_NUMBER could not be
    unambiguously normalized - never guessed at. See
    app/whatsapp/phone_normalizer.py."""
