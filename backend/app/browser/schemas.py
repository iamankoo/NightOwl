"""Pydantic request/response schemas for the browser automation API.
Converted from the internal dataclasses in models.py - never expose a
live Playwright object through these."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.browser.models import (
    BrowserSession,
    ButtonRole,
    CheckboxIntent,
    ElementType,
    FilePurpose,
    FormField,
    HumanInterventionEvent,
    PreSubmissionCheckResult,
    SelectorStrategy,
    SessionStatus,
    SubmissionResult,
)


class OpenBrowserRequest(BaseModel):
    url: str = Field(min_length=1)


class SessionAction(BaseModel):
    """Every action after /open targets an existing session by id."""

    session_id: str


class FillRequest(SessionAction):
    resume_id: uuid.UUID | None = None
    job_description: str | None = None


class AdvancePageRequest(SessionAction):
    pass


class SessionInfo(BaseModel):
    session_id: str
    status: SessionStatus
    current_url: str | None
    title: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_session(cls, session: BrowserSession) -> "SessionInfo":
        return cls(
            session_id=session.session_id,
            status=session.status,
            current_url=session.current_url,
            title=session.title,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )


class FieldSchema(BaseModel):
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
    page_url: str
    checked: bool | None
    button_role: ButtonRole | None
    file_purpose: FilePurpose | None
    confidence: float
    mapped_candidate_field: str | None
    question: str | None
    category: str | None
    source: str | None
    requires_human_review: bool
    review_reason: str | None
    filled: bool
    resolved_value: str | None
    resolved_bool: bool | None
    checkbox_intent: CheckboxIntent | None

    @classmethod
    def from_field(cls, f: FormField) -> "FieldSchema":
        return cls(
            field_id=f.field_id,
            element_type=f.element_type,
            input_type=f.input_type,
            name=f.name,
            id=f.id,
            label=f.label,
            placeholder=f.placeholder,
            aria_label=f.aria_label,
            required=f.required,
            visible=f.visible,
            enabled=f.enabled,
            options=f.options,
            selector_strategy=f.selector_strategy,
            page_url=f.page_url,
            checked=f.checked,
            button_role=f.button_role,
            file_purpose=f.file_purpose,
            confidence=f.confidence,
            mapped_candidate_field=f.mapped_candidate_field,
            question=f.question,
            category=f.category,
            source=f.source,
            requires_human_review=f.requires_human_review,
            review_reason=f.review_reason,
            filled=f.filled,
            resolved_value=f.resolved_value,
            resolved_bool=f.resolved_bool,
            checkbox_intent=f.checkbox_intent,
        )


class HumanInterventionSchema(BaseModel):
    status: str = "human_required"
    reason: str
    field: str | None = None
    question: str | None = None

    @classmethod
    def from_event(cls, event: HumanInterventionEvent) -> "HumanInterventionSchema":
        return cls(reason=event.reason, field=event.field, question=event.question)


class PageInfo(BaseModel):
    """Response for /open and /inspect - general page state, no form
    analysis (see AnalyzeFormResponse for that)."""

    session: SessionInfo
    visible_text_excerpt: str
    likely_form_present: bool
    likely_authentication_page: bool
    likely_captcha_present: bool


class AnalyzeFormResponse(BaseModel):
    session: SessionInfo
    fields: list[FieldSchema]
    navigation_buttons: list[FieldSchema]
    final_submission_buttons: list[FieldSchema]
    form_confidence: float
    intervention_events: list[HumanInterventionSchema]


class FillResponse(BaseModel):
    session: SessionInfo
    filled: list[FieldSchema]
    skipped: list[FieldSchema]
    intervention_events: list[HumanInterventionSchema]
    final_submission_blocked: bool


class SubmitResponse(BaseModel):
    session: SessionInfo
    passed: bool
    checks: dict[str, bool]
    failure_reasons: list[str]
    submitted: bool
    confirmed: bool
    confirmation_signal: str | None
    submission_reason: str | None

    @classmethod
    def build(
        cls,
        session: BrowserSession,
        check_result: PreSubmissionCheckResult,
        submission_result: SubmissionResult | None,
    ) -> "SubmitResponse":
        return cls(
            session=SessionInfo.from_session(session),
            passed=check_result.passed,
            checks=check_result.checks,
            failure_reasons=check_result.failure_reasons,
            submitted=submission_result.submitted if submission_result else False,
            confirmed=submission_result.confirmed if submission_result else False,
            confirmation_signal=submission_result.confirmation_signal if submission_result else None,
            submission_reason=submission_result.reason if submission_result else None,
        )


class BrowserStatusResponse(BaseModel):
    safe_mode: bool
    auto_submit: bool
    ai_provider: str
