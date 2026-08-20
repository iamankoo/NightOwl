"""Deterministic, rule-based detection of "is this a verification
email", and extraction of an OTP or a verification link from one -
never ChatGPT/Ollama (see the Phase 6C spec's "ChatGPT" boundary: email
relevance/content must be deterministic wherever possible). All matching
runs on app.gmail.security.sanitize_text's output, never raw HTML.
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from app.gmail.security import sanitize_text, strip_script_and_style

# Normalized (lowercased) - matching is substring-based on already
# sanitized/lowercased text, so "Verify Your Email!!" and "please verify
# your email address" both match "verify your email".
_VERIFICATION_PHRASES = (
    "verify your email",
    "verify your account",
    "confirm your email",
    "email verification",
    "complete your application",
    "one-time password",
    "one time password",
    "verification code",
    "security code",
    "application verification",
)

_OTP_PATTERN = re.compile(
    r"\b(?:verification code|security code|one[- ]time password|otp|confirmation code|access code|code)\b"
    r"\s*(?:is|:)?\s*[:\-]?\s*([A-Za-z0-9]{4,8})\b",
    re.IGNORECASE,
)

# Words that make a URL path/link-text look like a verification link,
# vs. an unrelated link (e.g. "unsubscribe", "privacy policy") also
# commonly present in the same email.
_LINK_KEYWORDS = ("verify", "verification", "confirm", "activate", "authenticate")

_EXPIRY_PATTERN = re.compile(
    r"(?:expires?|valid)\s*(?:in|for)?\s*(\d{1,3})\s*(minute|min|hour|hr)s?", re.IGNORECASE
)

_HREF_PATTERN = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
_BARE_URL_PATTERN = re.compile(r"https?://[^\s<>\"']+")


def normalize(text: str) -> str:
    return sanitize_text(text).lower()


def is_verification_email(subject: str, body: str) -> bool:
    haystack = normalize(subject) + " " + normalize(body)
    return any(phrase in haystack for phrase in _VERIFICATION_PHRASES)


def extract_otp(body: str) -> str | None:
    """Only ever returns a code CLEARLY labeled as a verification/OTP
    code - never an arbitrary number found in the email (e.g. an order
    number). See the Phase 6C spec's OTP-extraction example."""
    clean = sanitize_text(body)
    match = _OTP_PATTERN.search(clean)
    if not match:
        return None
    code = match.group(1)
    # A bare "code" label with a plausible-looking but non-code value
    # (e.g. "code: complete") is not a real OTP - require at least one digit.
    if not any(ch.isdigit() for ch in code):
        return None
    return code


def extract_expiry_minutes(body: str) -> int | None:
    clean = sanitize_text(body)
    match = _EXPIRY_PATTERN.search(clean)
    if not match:
        return None
    value = int(match.group(1))
    unit = match.group(2).lower()
    return value * 60 if unit.startswith("hour") or unit.startswith("hr") else value


@dataclass
class RankedLink:
    url: str
    score: float


def extract_verification_links(
    raw_body: str, sender_domain: str | None, application_domain: str | None
) -> list[RankedLink]:
    """Extracts and ranks candidate verification links - never opened by
    this module itself (see app/gmail/application_verification_service.py,
    which only ever hands a link back to JobProcessor/BrowserService
    after it's been strongly identified). Ranked, never blindly "the
    first link" or "the newest link"."""
    safe_body = strip_script_and_style(raw_body)
    candidates: dict[str, float] = {}
    for href in _HREF_PATTERN.findall(safe_body) + _BARE_URL_PATTERN.findall(safe_body):
        if href in candidates:
            continue
        candidates[href] = _score_link(href, sender_domain, application_domain)

    ranked = [RankedLink(url=url, score=score) for url, score in candidates.items() if score > 0]
    ranked.sort(key=lambda link: link.score, reverse=True)
    return ranked


def _score_link(url: str, sender_domain: str | None, application_domain: str | None) -> float:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()

    # A verification-related keyword in the URL is a HARD requirement -
    # domain match alone (e.g. an "About"/"Contact" link on the exact
    # same domain as the sender) must never be treated as a plausible
    # verification link. See the Phase 6C spec: "Only follow a link when
    # it is strongly identified as an application verification link."
    has_keyword = any(keyword in path for keyword in _LINK_KEYWORDS) or any(
        keyword in url.lower() for keyword in _LINK_KEYWORDS
    )
    if not has_keyword:
        return 0.0

    score = 0.5
    if application_domain and application_domain.lower() in host:
        score += 0.3
    if sender_domain and sender_domain.lower() in host:
        score += 0.2
    return round(score, 3)
