"""Pydantic request/response schemas for the /api/outreach/* API."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import OutreachType
from app.models.outreach_email import OutreachEmailStatus

# --- Templates ---------------------------------------------------------


class EmailTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    opportunity_type: OpportunityType | None = None
    outreach_type: OutreachType
    work_mode: WorkMode | None = None
    subject_template: str = Field(min_length=1, max_length=500)
    body_template: str = Field(min_length=1)
    is_active: bool = True
    is_default: bool = False


class EmailTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    opportunity_type: OpportunityType | None = None
    work_mode: WorkMode | None = None
    subject_template: str | None = Field(default=None, min_length=1, max_length=500)
    body_template: str | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    is_default: bool | None = None


class EmailTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    opportunity_type: OpportunityType | None
    outreach_type: OutreachType
    work_mode: WorkMode | None
    subject_template: str
    body_template: str
    is_active: bool
    is_default: bool
    created_at: datetime
    updated_at: datetime


class TemplateVariablePreviewRequest(BaseModel):
    subject_template: str = ""
    body_template: str = ""


class TemplateVariablePreviewResponse(BaseModel):
    subject: str
    body: str
    unresolved_variables: list[str]
    referenced_variables: list[str]


# --- Availability --------------------------------------------------------


class AvailabilityResultRead(BaseModel):
    opportunity_type: OpportunityType
    work_mode: WorkMode
    available: bool
    availability_date: date | None
    reason: str
    human_review_required: bool
    message: str


class AvailabilityRuleCreate(BaseModel):
    opportunity_type: OpportunityType
    work_mode: WorkMode | None = None
    available_immediately: bool = False
    available_from: date | None = None
    notes: str | None = None


class AvailabilityRuleUpdate(BaseModel):
    opportunity_type: OpportunityType | None = None
    work_mode: WorkMode | None = None
    available_immediately: bool | None = None
    available_from: date | None = None
    notes: str | None = None


class AvailabilityRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opportunity_type: OpportunityType
    work_mode: WorkMode | None
    available_immediately: bool
    available_from: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


# --- Draft / preview / send ---------------------------------------------


class ComposeOutreachRequest(BaseModel):
    recipient_email: EmailStr
    recipient_first_name: str | None = None
    recipient_full_name: str | None = None
    company_name: str = Field(min_length=1, max_length=255)
    role_title: str | None = None
    role_location: str | None = None
    job_url: str | None = None
    queue_item_id: uuid.UUID | None = None
    opportunity_type: OpportunityType
    outreach_type: OutreachType
    work_mode: WorkMode = WorkMode.UNSPECIFIED
    template_id: uuid.UUID | None = None
    resume_id: uuid.UUID | None = None
    attach_resume: bool = False
    use_ai_personalization: bool = False


class OutreachTemplateCandidate(BaseModel):
    id: uuid.UUID
    name: str


class OutreachDraftResponse(BaseModel):
    id: uuid.UUID | None
    recipient_email: str
    recipient_name: str | None
    company_name: str
    role_title: str | None
    role_location: str | None
    job_url: str | None
    queue_item_id: uuid.UUID | None
    opportunity_type: OpportunityType
    work_mode: WorkMode
    outreach_type: OutreachType
    template_id: uuid.UUID | None
    template_name: str | None
    resume_id: uuid.UUID | None
    resume_name: str | None
    attach_resume: bool
    subject: str
    body: str
    availability_message: str
    ai_personalization_used: bool
    status: OutreachEmailStatus | None
    is_valid: bool
    validation_errors: list[str]
    requires_human_review: bool
    review_reason: str | None
    duplicate_warning: str | None
    template_ambiguous: bool
    template_candidates: list[OutreachTemplateCandidate]


class SendOutreachRequest(BaseModel):
    outreach_email_id: uuid.UUID
    override_duplicate: bool = False


class OutreachEmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_email: str
    recipient_name: str | None
    company_name: str
    role_title: str | None
    job_url: str | None
    queue_item_id: uuid.UUID | None
    opportunity_type: OpportunityType
    work_mode: WorkMode
    outreach_type: OutreachType
    template_id: uuid.UUID | None
    resume_id: uuid.UUID | None
    attach_resume: bool
    subject: str
    body: str
    availability_message: str | None
    ai_personalization_used: bool
    status: OutreachEmailStatus
    requires_human_review: bool
    review_reason: str | None
    gmail_message_id: str | None
    gmail_thread_id: str | None
    sent_at: datetime | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class SendOutreachResponse(BaseModel):
    outreach_email: OutreachEmailRead
    duplicate_warning: str | None = None
