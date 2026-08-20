"""OutreachComposer - orchestrates a full outreach draft: loads candidate
context, resolves availability, selects a resume and template, renders
deterministic variables, optionally personalizes via AI, and validates the
result (Phase 6D spec section 13). This is the single place that ties
together every other app/outreach/* module - callers (the API routes)
never assemble a draft by hand.
"""
import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.services.candidate_context import CandidateContext
from app.agents.services.context_loader import load_candidate_context
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.resume_matcher import ResumeMatcher
from app.db.repositories import job_queue_repository, resume_repository
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import EmailTemplate, OutreachType
from app.models.resume import Resume
from app.outreach.availability_message import AvailabilityMessageGenerator
from app.outreach.availability_service import CandidateAvailabilityService
from app.outreach.duplicate_detector import find_recent_duplicate
from app.outreach.personalizer import OutreachPersonalizer
from app.outreach.template_renderer import render
from app.outreach.template_selector import OutreachTemplateSelector
from app.outreach.template_variables import RecipientInfo, RoleInfo, build_variables
from app.outreach.validator import DraftValidationInput, validate_draft

_OUTREACH_TYPE_LABEL: dict[OutreachType, str] = {
    OutreachType.RECRUITER_OUTREACH: "recruiter outreach",
    OutreachType.HIRING_MANAGER_OUTREACH: "hiring manager outreach",
    OutreachType.REFERRAL_REQUEST: "referral request",
    OutreachType.JOB_APPLICATION: "job application",
    OutreachType.FOLLOW_UP: "follow-up",
    OutreachType.GENERAL_INTRODUCTION: "general introduction",
}

# Outreach types that don't make sense without a specific role in mind.
_ROLE_REQUIRED_TYPES = {OutreachType.JOB_APPLICATION, OutreachType.FOLLOW_UP}

# Minimum resume match score (see ResumeMatcher/scoring.py) to
# auto-select a resume without human review - deliberately low: a resume
# with SOME matched skills is still better than guessing, but a
# zero-score resume (no extracted text or no overlap at all) never is.
_MIN_AUTO_RESUME_SCORE = 0.05


@dataclass
class ComposeRequest:
    recipient_email: str
    company_name: str
    opportunity_type: OpportunityType
    outreach_type: OutreachType
    work_mode: WorkMode = WorkMode.UNSPECIFIED
    recruiter_first_name: str | None = None
    recruiter_full_name: str | None = None
    role_title: str | None = None
    role_location: str | None = None
    job_url: str | None = None
    queue_item_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    resume_id: uuid.UUID | None = None
    attach_resume: bool = False
    use_ai_personalization: bool = False


@dataclass
class OutreachDraft:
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
    is_valid: bool
    validation_errors: list[str] = field(default_factory=list)
    requires_human_review: bool = False
    review_reason: str | None = None
    duplicate_warning: str | None = None
    template_ambiguous: bool = False
    template_candidates: list[EmailTemplate] = field(default_factory=list)


class OutreachComposer:
    def __init__(
        self,
        availability_service: CandidateAvailabilityService,
        message_generator: AvailabilityMessageGenerator,
        selector: OutreachTemplateSelector,
        job_analyzer: JobAnalyzer,
        resume_matcher: ResumeMatcher,
        personalizer: OutreachPersonalizer | None,
    ):
        self._availability_service = availability_service
        self._message_generator = message_generator
        self._selector = selector
        self._job_analyzer = job_analyzer
        self._resume_matcher = resume_matcher
        self._personalizer = personalizer

    async def compose(
        self, db: AsyncSession, request: ComposeRequest, templates: list[EmailTemplate]
    ) -> OutreachDraft:
        review_reasons: list[str] = []

        queue_item = None
        job_description: str | None = None
        if request.queue_item_id is not None:
            queue_item = await job_queue_repository.get(db, request.queue_item_id)
            if queue_item is not None:
                job_description = queue_item.job_description

        context = await load_candidate_context(db, resume=None)

        availability = await self._availability_service.is_available(
            db, request.opportunity_type, request.work_mode
        )
        availability_message = self._message_generator.generate(availability)
        if availability.human_review_required:
            review_reasons.append(availability.reason)

        resume, resume_review_reason = await self._select_resume(db, request, queue_item, job_description)
        if resume_review_reason:
            review_reasons.append(resume_review_reason)

        selection = self._selector.select(
            templates,
            request.outreach_type,
            request.opportunity_type,
            request.work_mode,
            explicit_template_id=request.template_id,
        )
        if selection.template is None:
            review_reasons.append(selection.reason or "No suitable template could be selected.")

        ai_intro = ""
        ai_used = False
        if request.use_ai_personalization and self._personalizer is not None:
            ai_intro, ai_used = await self._personalizer.personalize_intro(
                context,
                request.company_name,
                request.role_title,
                _OUTREACH_TYPE_LABEL[request.outreach_type],
            )

        subject, body, unresolved = self._render(
            selection.template, context, request, resume, availability_message, ai_intro
        )

        duplicate = await find_recent_duplicate(
            db, request.recipient_email, request.company_name, request.role_title
        )

        candidate_name = " ".join(
            filter(None, [context.profile.preferred_name or context.profile.first_name, context.profile.last_name])
        ).strip()

        validation = validate_draft(
            DraftValidationInput(
                recipient_email=request.recipient_email,
                company_name=request.company_name,
                role_title=request.role_title,
                role_required=request.outreach_type in _ROLE_REQUIRED_TYPES,
                candidate_name=candidate_name,
                unresolved_variables=unresolved,
                availability_human_review_required=availability.human_review_required,
                resume_required=request.attach_resume,
                resume_selected=resume is not None,
                template_selected=selection.template is not None,
            )
        )

        requires_human_review = bool(review_reasons) or not validation.is_valid
        review_reason = "; ".join(review_reasons) if review_reasons else None

        return OutreachDraft(
            recipient_email=request.recipient_email,
            recipient_name=request.recruiter_full_name or request.recruiter_first_name,
            company_name=request.company_name,
            role_title=request.role_title,
            role_location=request.role_location,
            job_url=request.job_url,
            queue_item_id=request.queue_item_id,
            opportunity_type=request.opportunity_type,
            work_mode=request.work_mode,
            outreach_type=request.outreach_type,
            template_id=selection.template.id if selection.template else None,
            template_name=selection.template.name if selection.template else None,
            resume_id=resume.id if resume else None,
            resume_name=resume.display_name if resume else None,
            attach_resume=request.attach_resume,
            subject=subject,
            body=body,
            availability_message=availability_message,
            ai_personalization_used=ai_used,
            is_valid=validation.is_valid,
            validation_errors=validation.errors,
            requires_human_review=requires_human_review,
            review_reason=review_reason,
            duplicate_warning=(
                f"An outreach email was already {duplicate.status.value} to {duplicate.recipient_email} "
                f"for {duplicate.company_name}"
                + (f" ({duplicate.role_title})" if duplicate.role_title else "")
                + "."
                if duplicate
                else None
            ),
            template_ambiguous=selection.ambiguous,
            template_candidates=selection.candidates if selection.ambiguous else [],
        )

    async def _select_resume(
        self, db: AsyncSession, request: ComposeRequest, queue_item, job_description: str | None
    ) -> tuple[Resume | None, str | None]:
        if request.resume_id is not None:
            resume = await resume_repository.get_resume(db, request.resume_id)
            if resume is None:
                return None, f"Selected resume {request.resume_id} was not found."
            return resume, None

        if queue_item is not None and queue_item.selected_resume_id is not None:
            resume = await resume_repository.get_resume(db, queue_item.selected_resume_id)
            if resume is not None:
                return resume, None

        if not request.attach_resume:
            # No resume requested and none explicitly/queue-selected -
            # nothing to auto-match for.
            return None, None

        if not job_description:
            return None, "No resume was selected and no job description is available to match against."

        resumes = await resume_repository.list_resumes(db)
        if not resumes:
            return None, "No resumes are available in the resume library."

        job_analysis = await self._job_analyzer.analyze(job_description)
        match_result = await self._resume_matcher.match_all(job_analysis, resumes)
        if not match_result.results or match_result.results[0].overall_score < _MIN_AUTO_RESUME_SCORE:
            return None, "No resume could be confidently matched to this role - select one manually."

        best = match_result.results[0]
        resume = next((r for r in resumes if r.id == best.resume_id), None)
        return resume, None

    def _render(
        self,
        template: EmailTemplate | None,
        context: CandidateContext,
        request: ComposeRequest,
        resume: Resume | None,
        availability_message: str,
        ai_intro: str,
    ) -> tuple[str, str, list[str]]:
        if template is None:
            return "", "", []

        variables = build_variables(
            context=context,
            recipient=RecipientInfo(
                email=request.recipient_email,
                recruiter_first_name=request.recruiter_first_name,
                recruiter_full_name=request.recruiter_full_name,
            ),
            role=RoleInfo(
                company_name=request.company_name,
                role_title=request.role_title,
                role_location=request.role_location,
            ),
            opportunity_type=request.opportunity_type,
            work_mode=request.work_mode,
            availability_message=availability_message,
            resume=resume,
            ai_personalized_intro=ai_intro,
        )

        subject_result = render(template.subject_template, variables)
        body_result = render(template.body_template, variables)
        unresolved = list(dict.fromkeys(subject_result.unresolved_variables + body_result.unresolved_variables))
        return subject_result.text, body_result.text, unresolved
