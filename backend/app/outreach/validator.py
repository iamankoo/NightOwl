"""Pre-send/pre-save validation for an outreach draft (Phase 6D spec
section 14). Never blocks saving a DRAFT (a draft can be incomplete while
the user is still working on it), but nothing may move past DRAFT/READY
into AWAITING_APPROVAL or SENDING while `errors` is non-empty - see
app/outreach/send_service.py.
"""
import re
from dataclasses import dataclass, field

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)


def is_valid_email_syntax(email: str) -> bool:
    return bool(email) and bool(_EMAIL_PATTERN.match(email.strip()))


@dataclass
class DraftValidationInput:
    recipient_email: str
    company_name: str | None
    role_title: str | None
    role_required: bool
    candidate_name: str
    unresolved_variables: list[str]
    availability_human_review_required: bool
    resume_required: bool
    resume_selected: bool
    template_selected: bool


def validate_draft(draft: DraftValidationInput) -> ValidationResult:
    errors: list[str] = []

    if not is_valid_email_syntax(draft.recipient_email):
        errors.append(f"'{draft.recipient_email}' is not a valid email address.")

    if not draft.template_selected:
        errors.append("No template could be selected for this draft - choose one explicitly.")

    if not draft.company_name or not draft.company_name.strip():
        errors.append("Company is required.")

    if draft.role_required and (not draft.role_title or not draft.role_title.strip()):
        errors.append("Role title is required for this outreach type.")

    if not draft.candidate_name or not draft.candidate_name.strip():
        errors.append(
            "Candidate name is not available - complete the candidate profile before sending outreach."
        )

    if draft.unresolved_variables:
        errors.append(
            "Template contains unresolved variables: " + ", ".join(draft.unresolved_variables)
        )

    if draft.availability_human_review_required:
        errors.append(
            "Availability could not be determined for this opportunity type/work mode - "
            "add a structured availability rule or resolve manually."
        )

    if draft.resume_required and not draft.resume_selected:
        errors.append("No resume could be confidently selected for this outreach.")

    return ValidationResult(is_valid=not errors, errors=errors)
