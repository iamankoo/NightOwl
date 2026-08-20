"""Turns the raw elements PageInspector extracted into structured
FormField objects: classifies element type, button role (crucially,
FINAL_SUBMISSION), file-input purpose, and picks a selector using the
most stable strategy available.

Works without relying on <form> boundaries, since modern application
forms (React/Vue/Angular, multi-container, JS-generated) frequently
don't have one well-formed <form> wrapping everything - detection is
signal-based (presence of application-shaped fields, resume upload,
labels, page text, URL) rather than structural-DOM-based.
"""
import logging
import re

from app.browser.models import (
    ButtonRole,
    ElementType,
    FilePurpose,
    FormField,
    SelectorStrategy,
)

logger = logging.getLogger(__name__)

_TYPE_MAP = {
    "text": ElementType.TEXT_INPUT,
    "email": ElementType.EMAIL_INPUT,
    "tel": ElementType.PHONE_INPUT,
    "password": ElementType.PASSWORD_INPUT,
    "number": ElementType.NUMBER_INPUT,
    "date": ElementType.DATE_INPUT,
    "datetime-local": ElementType.DATETIME_LOCAL_INPUT,
    "month": ElementType.MONTH_INPUT,
    "time": ElementType.TIME_INPUT,
    "textarea": ElementType.TEXTAREA,
    "select": ElementType.SELECT,
    "combobox-autocomplete": ElementType.AUTOCOMPLETE,
    "combobox-dropdown": ElementType.CUSTOM_DROPDOWN,
    "radio": ElementType.RADIO,
    "checkbox": ElementType.CHECKBOX,
    "file": ElementType.FILE_INPUT,
    "submit": ElementType.BUTTON,
    "button": ElementType.BUTTON,
    "link": ElementType.LINK,
}

# Longer/more specific phrases first so e.g. "save and continue" doesn't
# get caught by a bare "submit" substring check.
_FINAL_SUBMISSION_PHRASES = [
    "submit application",
    "send application",
    "finish application",
    "complete application",
    "final submit",
    "apply now",
    "submit my application",
    "submit",
    "apply",
    "send",
    "finish",
    "complete",
]
_NEXT_PHRASES = ["save and continue", "next", "continue"]
_BACK_PHRASES = ["previous", "back"]

_RESUME_HINT = re.compile(r"resume|cv\b", re.IGNORECASE)
_COVER_LETTER_HINT = re.compile(r"cover letter|cover_letter|coverletter", re.IGNORECASE)
_PORTFOLIO_HINT = re.compile(r"portfolio|work sample|writing sample", re.IGNORECASE)

_APPLICATION_SIGNAL_WORDS = (
    "resume",
    "cv",
    "cover letter",
    "apply",
    "application",
    "work experience",
    "years of experience",
    "linkedin",
    "expected salary",
    "work authorization",
    "sponsorship",
    "relocate",
)


def classify_button_role(text: str | None, input_type: str | None) -> ButtonRole:
    lowered = (text or "").strip().lower()
    if any(p in lowered for p in _BACK_PHRASES):
        return ButtonRole.NAVIGATION_BACK
    if any(p in lowered for p in _NEXT_PHRASES):
        return ButtonRole.NAVIGATION_NEXT
    if any(p in lowered for p in _FINAL_SUBMISSION_PHRASES):
        return ButtonRole.FINAL_SUBMISSION
    if input_type == "submit" and not lowered:
        # An unlabeled type="submit" button is, by default, treated as a
        # final submission action - erring toward BLOCKING is the safe
        # direction here, never the reverse.
        return ButtonRole.FINAL_SUBMISSION
    return ButtonRole.OTHER


def _classify_file_purpose(label: str | None, name: str | None, id_: str | None, accept: str | None) -> FilePurpose:
    haystack = " ".join(filter(None, [label, name, id_])) or ""
    if _RESUME_HINT.search(haystack):
        return FilePurpose.RESUME
    if _COVER_LETTER_HINT.search(haystack):
        return FilePurpose.COVER_LETTER
    if _PORTFOLIO_HINT.search(haystack):
        return FilePurpose.PORTFOLIO
    if haystack.strip():
        return FilePurpose.OTHER_DOCUMENT
    return FilePurpose.UNKNOWN


def _choose_selector(raw: dict) -> tuple[SelectorStrategy, str]:
    if raw.get("id"):
        return SelectorStrategy.ID, f'#{raw["id"]}'
    if raw.get("name"):
        return SelectorStrategy.NAME, f'[name="{raw["name"]}"]'
    if raw.get("aria_label"):
        return SelectorStrategy.ARIA_LABEL, f'[aria-label="{raw["aria_label"]}"]'
    if raw.get("placeholder"):
        return SelectorStrategy.PLACEHOLDER, f'[placeholder="{raw["placeholder"]}"]'
    return SelectorStrategy.NTH_OF_TYPE, f'[data-nightowl-id="{raw["nightowl_id"]}"]'


class FormDetector:
    """Stateless - operates on the raw list PageInspector returned."""

    def build_fields(self, raw_elements: list[dict], page_url: str) -> list[FormField]:
        fields: list[FormField] = []
        for raw in raw_elements:
            element_type = _TYPE_MAP.get(raw["type"], ElementType.OTHER)
            selector_strategy, selector = _choose_selector(raw)

            button_role = None
            file_purpose = None
            if raw["tag"] in ("button", "a") or raw["type"] in ("submit", "button"):
                element_type = ElementType.LINK if raw["tag"] == "a" else ElementType.BUTTON
                button_role = classify_button_role(raw.get("text"), raw.get("type"))
            elif element_type == ElementType.FILE_INPUT:
                file_purpose = _classify_file_purpose(
                    raw.get("label"), raw.get("name"), raw.get("id"), raw.get("accept")
                )

            # For radio/checkbox, `question` carries the surrounding
            # group's question (fieldset/legend or aria-label), not the
            # individual option's own label - FieldMapper needs both: the
            # option text stays in `label`, the group question goes here.
            group_question = raw.get("group_question") if element_type in (
                ElementType.RADIO,
                ElementType.CHECKBOX,
            ) else None

            fields.append(
                FormField(
                    field_id=raw["nightowl_id"],
                    element_type=element_type,
                    input_type=raw.get("type"),
                    name=raw.get("name"),
                    id=raw.get("id"),
                    label=raw.get("label") or raw.get("text"),
                    placeholder=raw.get("placeholder"),
                    aria_label=raw.get("aria_label"),
                    required=bool(raw.get("required")),
                    visible=bool(raw.get("visible")),
                    enabled=bool(raw.get("enabled")),
                    options=raw.get("options") or [],
                    selector_strategy=selector_strategy,
                    selector=selector,
                    page_url=page_url,
                    checked=raw.get("checked"),
                    button_role=button_role,
                    file_purpose=file_purpose,
                    question=group_question,
                    aria_controls=raw.get("aria_controls"),
                )
            )
        return fields

    def compute_form_confidence(self, fields: list[FormField], text_excerpt: str) -> float:
        """Rough 0..1 signal that this page hosts an application-style
        form - used only for UI/debugging context, never to gate safety
        behavior (detection of individual dangerous actions is always
        done per-field/per-button, not via this aggregate score)."""
        input_like = [
            f
            for f in fields
            if f.element_type
            in (
                ElementType.TEXT_INPUT,
                ElementType.EMAIL_INPUT,
                ElementType.PHONE_INPUT,
                ElementType.TEXTAREA,
                ElementType.SELECT,
                ElementType.FILE_INPUT,
                ElementType.DATE_INPUT,
                ElementType.DATETIME_LOCAL_INPUT,
                ElementType.MONTH_INPUT,
                ElementType.TIME_INPUT,
                ElementType.CUSTOM_DROPDOWN,
                ElementType.AUTOCOMPLETE,
            )
        ]
        if not input_like:
            return 0.0

        score = min(len(input_like) / 8.0, 0.6)
        if any(f.file_purpose == FilePurpose.RESUME for f in fields):
            score += 0.2
        if any(f.button_role == ButtonRole.FINAL_SUBMISSION for f in fields):
            score += 0.1
        lowered = text_excerpt.lower()
        if any(word in lowered for word in _APPLICATION_SIGNAL_WORDS):
            score += 0.1
        return round(min(score, 1.0), 2)
