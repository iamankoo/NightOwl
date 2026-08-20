"""OutreachComposer integration tests (Phase 6D spec sections 37/41).
Exercises the full compose() path against a real MySQL db_session -
CandidateAvailabilityRule/CandidateProfile rows are real, persisted
candidate data (composer.compose() calls
app.agents.services.context_loader.load_candidate_context and
CandidateAvailabilityService, both of which read the database directly).
Templates are passed in directly (compose()'s `templates` argument), so
these tests never touch the migration-seeded EmailTemplate rows.
"""
import uuid
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import delete

from app.agents.clients.ollama_client import OllamaClient
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.db.repositories import availability_rule_repository, resume_repository
from app.models.candidate_availability_rule import CandidateAvailabilityRule, OpportunityType, WorkMode
from app.models.candidate_profile import CandidateProfile
from app.models.email_template import EmailTemplate, OutreachType
from app.models.outreach_email import OutreachEmail, OutreachEmailStatus
from app.models.resume import ExtractionStatus, Resume
from app.outreach.availability_message import AvailabilityMessageGenerator
from app.outreach.availability_service import CandidateAvailabilityService
from app.outreach.composer import ComposeRequest, OutreachComposer
from app.outreach.template_selector import OutreachTemplateSelector


@pytest.fixture(autouse=True)
async def _clear_shared_tables(db_session):
    """Isolate from the migration-seeded availability rules and any real
    candidate profile - see tests/outreach/test_availability_service.py
    for why this is necessary (real, shared dev-DB data, not test
    fixtures). Rolled back with the rest of the test's transaction."""
    await db_session.execute(delete(CandidateAvailabilityRule))
    await db_session.execute(delete(CandidateProfile))


def _refusing_client() -> OllamaClient:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama/JobAnalyzer/ResumeMatcher should not be called in this scenario")

    return OllamaClient(base_url="http://fake-ollama", model="test-model", transport=httpx.MockTransport(refuse))


def make_composer(job_analyzer=None, resume_matcher=None, personalizer=None) -> OutreachComposer:
    client = _refusing_client()
    return OutreachComposer(
        availability_service=CandidateAvailabilityService(),
        message_generator=AvailabilityMessageGenerator(),
        selector=OutreachTemplateSelector(),
        job_analyzer=job_analyzer or JobAnalyzer(client),
        resume_matcher=resume_matcher or ResumeMatcher(client, ScoringWeights(0.4, 0.15, 0.2, 0.1, 0.15)),
        personalizer=personalizer,
    )


def make_template(**overrides) -> EmailTemplate:
    defaults = dict(
        id=uuid.uuid4(),
        name="Template",
        description=None,
        opportunity_type=None,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        work_mode=None,
        subject_template="Application for {{role.title}} — {{candidate.name}}",
        body_template="Hi {{recruiter.first_name}}, {{candidate.availability}} {{ai.personalized_intro}}",
        is_active=True,
        is_default=False,
    )
    defaults.update(overrides)
    return EmailTemplate(**defaults)


async def seed_profile(db_session, **overrides) -> CandidateProfile:
    defaults = dict(first_name="Ada", last_name="Lovelace", email="ada@example.com", phone="+1-555-0100")
    defaults.update(overrides)
    profile = CandidateProfile(**defaults)
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


def base_request(**overrides) -> ComposeRequest:
    defaults = dict(
        recipient_email="recruiter@acme.com",
        company_name="Acme",
        opportunity_type=OpportunityType.INTERNSHIP,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        work_mode=WorkMode.UNSPECIFIED,
        role_title="Backend Intern",
        recruiter_first_name="Alex",
    )
    defaults.update(overrides)
    return ComposeRequest(**defaults)


async def test_internship_draft_is_valid_and_renders(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    composer = make_composer()
    template = make_template()

    draft = await composer.compose(db_session, base_request(), [template])

    assert draft.is_valid is True
    assert draft.requires_human_review is False
    assert "Ada Lovelace" in draft.subject
    assert "immediately" in draft.availability_message.lower()
    assert draft.template_id == template.id
    assert draft.validation_errors == []


async def test_full_time_on_site_before_available_from_communicates_future_date(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session,
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.ON_SITE,
        available_immediately=False,
        available_from=date(2026, 12, 15),
    )
    composer = make_composer()
    template = make_template(opportunity_type=None, work_mode=None)

    draft = await composer.compose(
        db_session,
        base_request(
            opportunity_type=OpportunityType.FULL_TIME,
            work_mode=WorkMode.ON_SITE,
            outreach_type=OutreachType.RECRUITER_OUTREACH,
            role_title="Backend Engineer",
        ),
        [template],
    )

    # A legitimate future start date is a FACT to communicate, not an
    # unresolved-availability problem - see AvailabilityResult.available=
    # False + a concrete availability_date sets human_review_required=
    # False in availability_service._rule_to_result.
    assert "December 15, 2026" in draft.availability_message
    assert draft.requires_human_review is False
    assert draft.is_valid is True


async def test_full_time_on_site_after_available_from_reports_immediate(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session,
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.ON_SITE,
        available_immediately=False,
        available_from=date.today() - timedelta(days=1),
    )
    composer = make_composer()
    template = make_template(opportunity_type=None, work_mode=None)

    draft = await composer.compose(
        db_session,
        base_request(
            opportunity_type=OpportunityType.FULL_TIME,
            work_mode=WorkMode.ON_SITE,
            role_title="Backend Engineer",
        ),
        [template],
    )

    assert draft.requires_human_review is False
    assert draft.is_valid is True


async def test_hybrid_with_no_configured_rule_requires_human_review(db_session):
    await seed_profile(db_session)
    composer = make_composer()
    template = make_template(opportunity_type=None, work_mode=None)

    draft = await composer.compose(
        db_session,
        base_request(
            opportunity_type=OpportunityType.FULL_TIME,
            work_mode=WorkMode.HYBRID,
            role_title="Backend Engineer",
        ),
        [template],
    )

    assert draft.requires_human_review is True
    assert draft.is_valid is False
    assert draft.review_reason is not None


async def test_queue_linked_resume_is_used_without_calling_resume_matcher(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    resume_id = uuid.uuid4()
    resume = Resume(
        id=resume_id,
        original_filename="ada.pdf",
        display_name="Ada Resume",
        file_path="ada.pdf",
        file_type="pdf",
        file_size=10,
        extraction_status=ExtractionStatus.SUCCESS,
    )
    db_session.add(resume)
    await db_session.commit()

    from app.db.repositories import job_queue_repository
    from app.models.job_queue_item import QueueInputType, QueueStatus

    queue_item = await job_queue_repository.create(
        db_session,
        input_type=QueueInputType.URL,
        input_value="https://example.com/job",
        status=QueueStatus.READY_TO_APPLY,
        company_name="Acme",
        role_title="Backend Intern",
        selected_resume_id=resume_id,
    )
    queue_item_id = queue_item.id

    composer = make_composer()
    template = make_template()

    draft = await composer.compose(
        db_session,
        base_request(queue_item_id=queue_item_id, attach_resume=True),
        [template],
    )

    assert draft.resume_id == resume_id
    assert draft.resume_name == "Ada Resume"


async def test_explicit_resume_id_wins_over_queue_selected_resume(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    queue_resume = await resume_repository.create_resume(
        db_session,
        original_filename="queue.pdf",
        display_name="Queue Resume",
        file_path="queue.pdf",
        file_type="pdf",
        file_size=10,
        extraction_status=ExtractionStatus.SUCCESS,
    )
    # Captured immediately: resume_repository.create_resume() commits,
    # which (expire_on_commit=True, the session default) expires every
    # other ORM object already loaded in this session - accessing
    # queue_resume.id AFTER the next create_resume() call below would
    # trigger an implicit lazy-reload that fails outside SQLAlchemy's
    # async greenlet context.
    queue_resume_id = queue_resume.id
    explicit_resume = await resume_repository.create_resume(
        db_session,
        original_filename="explicit.pdf",
        display_name="Explicit Resume",
        file_path="explicit.pdf",
        file_type="pdf",
        file_size=10,
        extraction_status=ExtractionStatus.SUCCESS,
    )
    explicit_resume_id = explicit_resume.id
    from app.db.repositories import job_queue_repository
    from app.models.job_queue_item import QueueInputType, QueueStatus

    queue_item = await job_queue_repository.create(
        db_session,
        input_type=QueueInputType.URL,
        input_value="https://example.com/job",
        status=QueueStatus.READY_TO_APPLY,
        company_name="Acme",
        selected_resume_id=queue_resume_id,
    )
    queue_item_id = queue_item.id

    composer = make_composer()
    template = make_template()

    draft = await composer.compose(
        db_session,
        base_request(queue_item_id=queue_item_id, resume_id=explicit_resume_id, attach_resume=True),
        [template],
    )

    assert draft.resume_id == explicit_resume_id


async def test_attach_resume_requested_with_no_resume_and_no_jd_requires_review(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    composer = make_composer()
    template = make_template()

    draft = await composer.compose(
        db_session,
        base_request(attach_resume=True),
        [template],
    )

    assert draft.resume_id is None
    assert draft.requires_human_review is True
    assert "resume" in (draft.review_reason or "").lower()


async def test_duplicate_prior_send_surfaces_as_non_blocking_warning(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    prior = OutreachEmail(
        recipient_email="recruiter@acme.com",
        recipient_name=None,
        company_name="Acme",
        role_title="Backend Intern",
        opportunity_type=OpportunityType.INTERNSHIP,
        work_mode=WorkMode.UNSPECIFIED,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        subject="Subject",
        body="Body",
        status=OutreachEmailStatus.SENT,
    )
    db_session.add(prior)
    await db_session.commit()

    composer = make_composer()
    template = make_template()

    draft = await composer.compose(db_session, base_request(), [template])

    assert draft.duplicate_warning is not None
    # A duplicate is a warning, never an automatic block.
    assert draft.is_valid is True


async def test_ambiguous_template_selection_surfaces_candidates_and_is_invalid(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    template_a = make_template(name="A")
    template_b = make_template(name="B")
    composer = make_composer()

    draft = await composer.compose(db_session, base_request(), [template_a, template_b])

    assert draft.template_ambiguous is True
    assert {t.id for t in draft.template_candidates} == {template_a.id, template_b.id}
    assert draft.is_valid is False
    assert draft.template_id is None


async def test_unknown_explicit_template_id_requires_review_without_crashing(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    composer = make_composer()
    template = make_template()

    draft = await composer.compose(
        db_session, base_request(template_id=uuid.uuid4()), [template]
    )

    assert draft.template_id is None
    assert draft.requires_human_review is True


async def test_unknown_explicit_resume_id_requires_review_without_crashing(db_session):
    await seed_profile(db_session)
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    composer = make_composer()
    template = make_template()

    draft = await composer.compose(
        db_session, base_request(resume_id=uuid.uuid4()), [template]
    )

    assert draft.resume_id is None
    assert draft.requires_human_review is True
