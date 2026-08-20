"""Plain-text WhatsApp message construction (Phase 6E spec section 32 -
NOT the Phase 6D email template engine; deliberately small, deterministic,
and dedicated to this one message shape rather than a general renderer).
Every value here comes from the JobApplication row that triggered it
(and, optionally, the JobAnalysis computed earlier in that same pipeline
run for `opportunity_type`) - never fabricated, never a different resume/
company/role than what was actually used. Kept well under WhatsApp's
message-length practical limit (Phase 6E spec section 33) - no job
description or resume content is ever included, only these few labeled
facts.
"""
from datetime import datetime


def _format_time(value: datetime) -> str:
    # "17 Aug 2026, 4:30 PM" - portable strftime directives only (no
    # platform-specific %-d/%-I, neither of which is supported on
    # Windows) - the day and hour are computed manually instead.
    hour12 = value.strftime("%I").lstrip("0") or "12"
    return f"{value.day} {value.strftime('%b %Y')}, {hour12}:{value.strftime('%M %p')}"


def render_application_submitted_message(
    company: str,
    role: str,
    resume_name: str | None,
    status_label: str,
    submitted_at: datetime,
    location: str | None = None,
    opportunity_type: str | None = None,
    application_url: str | None = None,
) -> str:
    lines = [
        "🌙 NightOwl Application Update",
        "",
        "✅ Application Submitted",
        "",
        f"Company: {company}",
        f"Role: {role}",
    ]
    if opportunity_type:
        lines.append(f"Type: {opportunity_type}")
    lines.append(f"Resume: {resume_name or 'Not recorded'}")
    if location:
        lines.append(f"Location: {location}")
    lines.append(f"Status: {status_label}")
    lines.append(f"Time: {_format_time(submitted_at)}")
    if application_url:
        lines.append(f"Application URL: {application_url}")
    return "\n".join(lines)


def render_test_message() -> str:
    return "🌙 NightOwl Test\n\nWhatsApp notifications are connected successfully."


def render_captcha_required_message(
    company: str | None,
    role: str | None,
    application_url: str | None = None,
) -> str:
    """Phase 7E - sent once when a CAPTCHA/security challenge pauses an
    application. Never includes CAPTCHA content, page HTML, or any
    credential - only the same labeled facts render_application_submitted_
    message already exposes (company/role/URL)."""
    lines = [
        "🌙 NightOwl Application Update",
        "",
        "🚨 CAPTCHA Required",
        "",
        f"Company: {company or 'Not recorded'}",
        f"Role: {role or 'Not recorded'}",
        "",
        "The application is filled up to the security verification step.",
        "The existing browser session is preserved - nothing was restarted.",
        "Open/restore the existing browser and complete the legitimate verification to continue.",
    ]
    if application_url:
        lines.append(f"Application URL: {application_url}")
    return "\n".join(lines)
