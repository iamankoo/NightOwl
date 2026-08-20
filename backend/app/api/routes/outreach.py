"""Cold email / recruiter outreach API (Phase 6D). Every route delegates
to app/outreach/* - no template rendering, availability logic, or send
logic lives here.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.services.context_loader import load_candidate_context
from app.api.deps import get_availability_message_generator, get_availability_service, get_outreach_composer, get_outreach_send_service
from app.db.repositories import availability_rule_repository, outreach_email_repository
from app.db.repositories.generic import CRUDRepository
from app.db.session import get_db
from app.models.candidate_availability_rule import CandidateAvailabilityRule, OpportunityType, WorkMode
from app.models.email_template import EmailTemplate
from app.models.outreach_email import OutreachEmail, OutreachEmailStatus
from app.outreach.api_schemas import (
    AvailabilityResultRead,
    AvailabilityRuleCreate,
    AvailabilityRuleRead,
    AvailabilityRuleUpdate,
    ComposeOutreachRequest,
    EmailTemplateCreate,
    EmailTemplateRead,
    EmailTemplateUpdate,
    OutreachDraftResponse,
    OutreachEmailRead,
    OutreachTemplateCandidate,
    SendOutreachRequest,
    SendOutreachResponse,
    TemplateVariablePreviewRequest,
    TemplateVariablePreviewResponse,
)
from app.outreach.availability_message import AvailabilityMessageGenerator
from app.outreach.availability_service import AvailabilityResult, CandidateAvailabilityService
from app.outreach.composer import ComposeRequest, OutreachComposer
from app.outreach.send_service import OutreachSendError, OutreachSendService
from app.outreach.template_renderer import extract_variables, render
from app.outreach.template_variables import RecipientInfo, RoleInfo, build_variables

router = APIRouter(prefix="/outreach", tags=["outreach"])

_template_repo = CRUDRepository(EmailTemplate)
_availability_repo = CRUDRepository(CandidateAvailabilityRule)


# --- Templates -----------------------------------------------------------


@router.get("/templates", response_model=list[EmailTemplateRead])
async def list_templates(db: AsyncSession = Depends(get_db)) -> list[EmailTemplate]:
    return await _template_repo.list_all(db)


@router.post("/templates", response_model=EmailTemplateRead, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: EmailTemplateCreate, db: AsyncSession = Depends(get_db)
) -> EmailTemplate:
    return await _template_repo.create(db, **payload.model_dump())


@router.put("/templates/{template_id}", response_model=EmailTemplateRead)
async def update_template(
    template_id: uuid.UUID, payload: EmailTemplateUpdate, db: AsyncSession = Depends(get_db)
) -> EmailTemplate:
    template = await _template_repo.get(db, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    updates = payload.model_dump(exclude_unset=True)
    return await _template_repo.update(db, template, **updates)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(template_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> None:
    template = await _template_repo.get(db, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    await _template_repo.delete(db, template)


@router.post("/templates/preview", response_model=TemplateVariablePreviewResponse)
async def preview_template(
    payload: TemplateVariablePreviewRequest,
    db: AsyncSession = Depends(get_db),
    availability_service: CandidateAvailabilityService = Depends(get_availability_service),
    message_generator: AvailabilityMessageGenerator = Depends(get_availability_message_generator),
) -> TemplateVariablePreviewResponse:
    """Renders a template against the candidate's REAL data plus
    illustrative placeholder company/role/recruiter values, so the
    template editor can show what an email would actually look like -
    never fabricates candidate facts, only the example company/role/
    recruiter context is illustrative."""
    context = await load_candidate_context(db, resume=None)
    availability = await availability_service.is_available(db, OpportunityType.FULL_TIME, WorkMode.REMOTE)
    availability_message = message_generator.generate(availability) or "[availability not yet configured]"

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="recruiter@example.com", recruiter_first_name="Alex"),
        role=RoleInfo(company_name="Example Corp", role_title="Software Engineer", role_location="Remote"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message=availability_message,
        resume=None,
        ai_personalized_intro="[AI-personalized introduction would appear here]",
    )
    subject_result = render(payload.subject_template, variables)
    body_result = render(payload.body_template, variables)
    referenced = list(
        dict.fromkeys(extract_variables(payload.subject_template) + extract_variables(payload.body_template))
    )
    unresolved = list(dict.fromkeys(subject_result.unresolved_variables + body_result.unresolved_variables))
    return TemplateVariablePreviewResponse(
        subject=subject_result.text,
        body=body_result.text,
        unresolved_variables=unresolved,
        referenced_variables=referenced,
    )


# --- Availability ----------------------------------------------------------


def _to_availability_read(result: AvailabilityResult, message_generator: AvailabilityMessageGenerator) -> AvailabilityResultRead:
    return AvailabilityResultRead(
        opportunity_type=result.opportunity_type,
        work_mode=result.work_mode,
        available=result.available,
        availability_date=result.availability_date,
        reason=result.reason,
        human_review_required=result.human_review_required,
        message=message_generator.generate(result),
    )


@router.get("/availability", response_model=list[AvailabilityResultRead])
async def get_availability(
    db: AsyncSession = Depends(get_db),
    availability_service: CandidateAvailabilityService = Depends(get_availability_service),
    message_generator: AvailabilityMessageGenerator = Depends(get_availability_message_generator),
) -> list[AvailabilityResultRead]:
    results = await availability_service.snapshot(db)
    return [_to_availability_read(r, message_generator) for r in results]


@router.get("/availability-rules", response_model=list[AvailabilityRuleRead])
async def list_availability_rules(db: AsyncSession = Depends(get_db)) -> list[CandidateAvailabilityRule]:
    return await availability_rule_repository.list_all(db)


@router.post("/availability-rules", response_model=AvailabilityRuleRead, status_code=status.HTTP_201_CREATED)
async def create_availability_rule(
    payload: AvailabilityRuleCreate, db: AsyncSession = Depends(get_db)
) -> CandidateAvailabilityRule:
    return await _availability_repo.create(db, **payload.model_dump())


@router.put("/availability-rules/{rule_id}", response_model=AvailabilityRuleRead)
async def update_availability_rule(
    rule_id: uuid.UUID, payload: AvailabilityRuleUpdate, db: AsyncSession = Depends(get_db)
) -> CandidateAvailabilityRule:
    rule = await availability_rule_repository.get(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Availability rule not found.")
    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items()}
    return await availability_rule_repository.save(db, rule, **updates)


@router.delete("/availability-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_availability_rule(rule_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> None:
    rule = await availability_rule_repository.get(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Availability rule not found.")
    await availability_rule_repository.delete(db, rule)


# --- Draft / preview / send -----------------------------------------------


def _to_compose_request(payload: ComposeOutreachRequest) -> ComposeRequest:
    return ComposeRequest(
        recipient_email=str(payload.recipient_email),
        company_name=payload.company_name,
        opportunity_type=payload.opportunity_type,
        outreach_type=payload.outreach_type,
        work_mode=payload.work_mode,
        recruiter_first_name=payload.recipient_first_name,
        recruiter_full_name=payload.recipient_full_name,
        role_title=payload.role_title,
        role_location=payload.role_location,
        job_url=payload.job_url,
        queue_item_id=payload.queue_item_id,
        template_id=payload.template_id,
        resume_id=payload.resume_id,
        attach_resume=payload.attach_resume,
        use_ai_personalization=payload.use_ai_personalization,
    )


def _to_draft_response(draft, draft_id: uuid.UUID | None, draft_status: OutreachEmailStatus | None) -> OutreachDraftResponse:
    return OutreachDraftResponse(
        id=draft_id,
        recipient_email=draft.recipient_email,
        recipient_name=draft.recipient_name,
        company_name=draft.company_name,
        role_title=draft.role_title,
        role_location=draft.role_location,
        job_url=draft.job_url,
        queue_item_id=draft.queue_item_id,
        opportunity_type=draft.opportunity_type,
        work_mode=draft.work_mode,
        outreach_type=draft.outreach_type,
        template_id=draft.template_id,
        template_name=draft.template_name,
        resume_id=draft.resume_id,
        resume_name=draft.resume_name,
        attach_resume=draft.attach_resume,
        subject=draft.subject,
        body=draft.body,
        availability_message=draft.availability_message,
        ai_personalization_used=draft.ai_personalization_used,
        status=draft_status,
        is_valid=draft.is_valid,
        validation_errors=draft.validation_errors,
        requires_human_review=draft.requires_human_review,
        review_reason=draft.review_reason,
        duplicate_warning=draft.duplicate_warning,
        template_ambiguous=draft.template_ambiguous,
        template_candidates=[OutreachTemplateCandidate(id=t.id, name=t.name) for t in draft.template_candidates],
    )


@router.post("/preview", response_model=OutreachDraftResponse)
async def preview_outreach(
    payload: ComposeOutreachRequest,
    db: AsyncSession = Depends(get_db),
    composer: OutreachComposer = Depends(get_outreach_composer),
) -> OutreachDraftResponse:
    templates = await _template_repo.list_all(db)
    draft = await composer.compose(db, _to_compose_request(payload), templates)
    return _to_draft_response(draft, draft_id=None, draft_status=None)


@router.post("/draft", response_model=OutreachDraftResponse, status_code=status.HTTP_201_CREATED)
async def create_draft(
    payload: ComposeOutreachRequest,
    db: AsyncSession = Depends(get_db),
    composer: OutreachComposer = Depends(get_outreach_composer),
) -> OutreachDraftResponse:
    templates = await _template_repo.list_all(db)
    draft = await composer.compose(db, _to_compose_request(payload), templates)

    saved_status = OutreachEmailStatus.READY if draft.is_valid and not draft.requires_human_review else OutreachEmailStatus.DRAFT
    saved = await outreach_email_repository.create(
        db,
        recipient_email=draft.recipient_email,
        recipient_name=draft.recipient_name,
        company_name=draft.company_name,
        role_title=draft.role_title,
        job_url=draft.job_url,
        queue_item_id=draft.queue_item_id,
        opportunity_type=draft.opportunity_type,
        work_mode=draft.work_mode,
        outreach_type=draft.outreach_type,
        template_id=draft.template_id,
        resume_id=draft.resume_id,
        attach_resume=draft.attach_resume,
        subject=draft.subject,
        body=draft.body,
        availability_message=draft.availability_message,
        ai_personalization_used=draft.ai_personalization_used,
        status=saved_status,
        requires_human_review=draft.requires_human_review,
        review_reason=draft.review_reason,
    )
    return _to_draft_response(draft, draft_id=saved.id, draft_status=saved.status)


@router.get("/history", response_model=list[OutreachEmailRead])
async def outreach_history(db: AsyncSession = Depends(get_db)) -> list[OutreachEmail]:
    return await outreach_email_repository.list_all(db)


@router.get("/{outreach_id}", response_model=OutreachEmailRead)
async def get_outreach_email(outreach_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> OutreachEmail:
    item = await outreach_email_repository.get(db, outreach_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email not found.")
    return item


@router.post("/send", response_model=SendOutreachResponse)
async def send_outreach(
    payload: SendOutreachRequest,
    db: AsyncSession = Depends(get_db),
    send_service: OutreachSendService = Depends(get_outreach_send_service),
) -> SendOutreachResponse:
    outreach_email = await outreach_email_repository.get(db, payload.outreach_email_id)
    if outreach_email is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email not found.")

    try:
        result = await send_service.send(db, outreach_email, override_duplicate=payload.override_duplicate)
    except OutreachSendError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return SendOutreachResponse(outreach_email=result.outreach_email, duplicate_warning=result.duplicate_warning)


@router.post("/{outreach_id}/cancel", response_model=OutreachEmailRead)
async def cancel_outreach(outreach_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> OutreachEmail:
    item = await outreach_email_repository.get(db, outreach_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email not found.")
    if item.status == OutreachEmailStatus.SENT:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot cancel an already-sent outreach email.")
    return await outreach_email_repository.save(db, item, status=OutreachEmailStatus.CANCELLED)
