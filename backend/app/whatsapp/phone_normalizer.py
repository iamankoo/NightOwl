"""Deterministic phone-number normalization for the ONE configured
WhatsApp notification number (Phase 6E spec section 5). This is
deliberately narrow - it is never used to guess a country code for an
arbitrary/external recipient, only to interpret the single trusted
WHATSAPP_NOTIFICATION_NUMBER value from NightOwl's own configuration. An
ambiguous input is always a configuration error, never a guess.
"""
import re

from app.whatsapp.exceptions import WhatsAppConfigurationError


def normalize_number(raw: str, default_country_code: str) -> str:
    """Returns digits-only international format (no leading "+").

    Accepts, for the configured `default_country_code` (e.g. "91"):
      - "+91XXXXXXXXXX"       (explicit country code)
      - "91XXXXXXXXXX"        (country code, no "+")
      - "XXXXXXXXXX"          (bare local number - assumes default_country_code)
    """
    if not raw or not raw.strip():
        raise WhatsAppConfigurationError("No WhatsApp notification number is configured.")

    trimmed = raw.strip()
    digits = re.sub(r"\D", "", trimmed)
    country_code = re.sub(r"\D", "", default_country_code)

    if not digits:
        raise WhatsAppConfigurationError(f"'{raw}' does not look like a phone number.")

    if trimmed.startswith("+"):
        if len(digits) < 8 or len(digits) > 15:
            raise WhatsAppConfigurationError(
                f"'{raw}' is not a valid international phone number (expected 8-15 digits)."
            )
        return digits

    if digits.startswith(country_code) and len(digits) == len(country_code) + 10:
        return digits

    if len(digits) == 10:
        return country_code + digits

    raise WhatsAppConfigurationError(
        f"Could not unambiguously normalize WhatsApp number '{raw}' for country code "
        f"+{country_code} - provide it as +<countrycode><number>."
    )


def mask_number(normalized_digits: str) -> str:
    """"919876541234" -> "+91******1234" - shows the leading 2 digits
    (country code, for the common 2-digit-country-code case this app
    defaults to) and the trailing 4, masking everything in between.
    Never exposes the full number through the API (Phase 6E spec section
    9's masked-recipient example).
    """
    if not normalized_digits:
        return ""
    if len(normalized_digits) <= 6:
        return "+" + "*" * len(normalized_digits)
    prefix = normalized_digits[:2]
    tail = normalized_digits[-4:]
    hidden_len = len(normalized_digits) - len(prefix) - len(tail)
    return f"+{prefix}{'*' * hidden_len}{tail}"
