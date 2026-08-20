"""Internal domain models for the browser automation engine. Kept
separate from schemas.py (the API-facing Pydantic layer) because
BrowserSession holds a live Playwright Page/BrowserContext, which is not
serializable and must never leak into an HTTP response.
"""
import enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page


class SessionStatus(str, enum.Enum):
    CREATED = "created"
    NAVIGATING = "navigating"
    READY = "ready"
    INSPECTING = "inspecting"
    FILLING = "filling"
    WAITING_FOR_HUMAN = "waiting_for_human"
    # More specific than WAITING_FOR_HUMAN, for the dashboard to show a
    # targeted message/action - both are still "paused for a human",
    # never auto-resolved.
    WAITING_FOR_CAPTCHA = "waiting_for_captcha"
    WAITING_FOR_AUTH = "waiting_for_auth"
    # Phase 6C - the application itself (not Google) is asking the
    # candidate to check email for an OTP/verification link. Distinct
    # from WAITING_FOR_AUTH (a site LOGIN page).
    WAITING_FOR_EMAIL_VERIFICATION = "waiting_for_email_verification"
    READY_TO_SUBMIT = "ready_to_submit"
    SUBMITTING = "submitting"
    SUBMITTED = "submitted"
    SUBMISSION_UNCONFIRMED = "submission_unconfirmed"
    COMPLETED = "completed"
    FAILED = "failed"
    CLOSED = "closed"


class ElementType(str, enum.Enum):
    TEXT_INPUT = "text_input"
    EMAIL_INPUT = "email_input"
    PHONE_INPUT = "phone_input"
    PASSWORD_INPUT = "password_input"
    NUMBER_INPUT = "number_input"
    DATE_INPUT = "date_input"
    DATETIME_LOCAL_INPUT = "datetime_local_input"
    MONTH_INPUT = "month_input"
    TIME_INPUT = "time_input"
    TEXTAREA = "textarea"
    SELECT = "select"
    CUSTOM_DROPDOWN = "custom_dropdown"  # React Select/Radix/MUI/role=listbox trigger
    AUTOCOMPLETE = "autocomplete"  # type-to-search combobox
    RADIO = "radio"
    CHECKBOX = "checkbox"
    FILE_INPUT = "file_input"
    BUTTON = "button"
    LINK = "link"
    OTHER = "other"


class SelectorStrategy(str, enum.Enum):
    """Priority order FormDetector uses when choosing a selector: the
    most stable identifier available wins, so filling still works if the
    page's markup shifts slightly between an inspect and a later fill."""

    ID = "id"
    NAME = "name"
    ARIA_LABEL = "aria_label"
    PLACEHOLDER = "placeholder"
    NTH_OF_TYPE = "nth_of_type"


class ButtonRole(str, enum.Enum):
    NAVIGATION_NEXT = "navigation_next"
    NAVIGATION_BACK = "navigation_back"
    FINAL_SUBMISSION = "final_submission"
    OTHER = "other"


class FilePurpose(str, enum.Enum):
    RESUME = "resume"
    COVER_LETTER = "cover_letter"
    PORTFOLIO = "portfolio"
    OTHER_DOCUMENT = "other_document"
    UNKNOWN = "unknown"


class CheckboxIntent(str, enum.Enum):
    """What a checkbox is actually asking - decides whether FieldMapper
    may resolve it automatically at all. Only FACTUAL checkboxes are ever
    auto-checked/unchecked (see field_mapper._map_checkbox); CONSENT_LEGAL
    and MARKETING default to left-alone/human-review regardless of
    confidence."""

    FACTUAL = "factual"
    CONSENT_LEGAL = "consent_legal"
    MARKETING = "marketing"
    UNKNOWN = "unknown"


@dataclass
class FormField:
    field_id: str
    element_type: ElementType
    input_type: str | None
    name: str | None
    id: str | None
    label: str | None
    placeholder: str | None
    aria_label: str | None
    required: bool
    visible: bool
    enabled: bool
    options: list[str]
    selector_strategy: SelectorStrategy
    selector: str
    page_url: str
    checked: bool | None = None
    button_role: ButtonRole | None = None
    file_purpose: FilePurpose | None = None
    checkbox_intent: CheckboxIntent | None = None
    # Structural id of a combobox/autocomplete's associated option-list
    # container (aria-controls) - aria-expanded is deliberately NOT
    # stored here since it's live/transient state that goes stale between
    # inspect and fill; FormFiller re-reads it from the DOM when needed.
    aria_controls: str | None = None
    # Populated by FieldMapper / FormFiller, not FormDetector:
    confidence: float = 0.0
    mapped_candidate_field: str | None = None
    question: str | None = None
    category: str | None = None
    source: str | None = None
    requires_human_review: bool = False
    review_reason: str | None = None
    filled: bool = False
    # Populated by FieldMapper as the resolved answer (text/option-label
    # for text/select/radio fields); resolved_bool is used for checkboxes.
    # FormFiller reads these - it never re-derives an answer itself.
    resolved_value: str | None = None
    resolved_bool: bool | None = None


@dataclass
class FormSnapshot:
    url: str
    title: str
    fields: list[FormField] = field(default_factory=list)


@dataclass
class HumanInterventionEvent:
    reason: str
    field: str | None = None
    question: str | None = None


@dataclass
class PreSubmissionCheckResult:
    """The outcome of BrowserService's 11-point pre-submission safety
    check (see browser_service.py::_run_pre_submission_checks). `passed`
    is True only if every individual check in `checks` passed - AUTO_SUBMIT
    must never proceed otherwise."""

    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    failure_reasons: list[str] = field(default_factory=list)


@dataclass
class SubmissionResult:
    """Outcome of an actual (AUTO_SUBMIT=true) submission attempt.
    `submitted` means the button was clicked; `confirmed` means a
    confirmation signal (URL change, success text, confirmation element)
    was subsequently found. submitted=True, confirmed=False is a real,
    important state (SUBMISSION_UNCONFIRMED) - it must never be reported
    to the user as a successful application."""

    submitted: bool
    confirmed: bool
    confirmation_signal: str | None = None
    reason: str | None = None


@dataclass
class BrowserSession:
    session_id: str
    status: SessionStatus
    current_url: str | None
    title: str | None
    created_at: datetime
    updated_at: datetime
    context: "BrowserContext | None" = field(default=None, repr=False)
    page: "Page | None" = field(default=None, repr=False)
    intervention_events: list[HumanInterventionEvent] = field(default_factory=list)
    # Set once a WAITING_FOR_CAPTCHA/WAITING_FOR_AUTH pause is confirmed
    # resolved by re-inspection (see browser_service.resume_after_human) -
    # informational only, never used to skip a real re-check.
    last_resume_check_passed: bool | None = None
    submission_result: SubmissionResult | None = None
    # Domain captured right after the initial navigation succeeded - used
    # by the pre-submission checklist to detect an unexpected cross-domain
    # redirect before ever clicking a final-submission button.
    origin_domain: str | None = None
    # Set when open_url() used a persistent (not ephemeral) browser
    # context (see BrowserManager.new_persistent_context) - such a
    # session's context is intentionally left running on close() so a
    # manual login (e.g. Google/Gmail) survives for the next session.
    persistent_profile_dir: str | None = None

    def touch(self, status: SessionStatus | None = None) -> None:
        if status is not None:
            self.status = status
        self.updated_at = datetime.utcnow()
