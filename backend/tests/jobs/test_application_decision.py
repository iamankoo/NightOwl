"""Phase 7D - JobProcessor's application-decision gate (consumes the
Phase 7C JobMatchResult) and the company-discovery fallback. Real
Chromium/local-fixture-server tests, same pattern as test_processor.py -
no live external site, Ollama mocked via httpx.MockTransport.
"""
import json
import uuid

import httpx

from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.job_matching_service import JobMatchingService
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.core.config import Settings
from app.db.repositories import job_application_repository
from app.discovery.job_discovery import DiscoveredJob
from app.discovery.results import CompanyDiscoveryResult
from app.jobs import queue_service
from app.jobs.processor import JobProcessor
from app.jobs.schemas import QueueItemInput
from app.models.education import EducationEntry
from app.models.experience import ExperienceEntry, ExperienceType
from app.models.job_queue_item import QueueInputType, QueueStatus
from app.models.skill import Skill
from app.outreach.availability_service import CandidateAvailabilityService
from app.services import resume_service
from app.services.resume_service import ResumeUpload
from tests.helpers import make_minimal_pdf
from tests.jobs.conftest import (
    VALID_RESUME_ASSESSMENT,
    make_browser_service,
    make_ollama_client,
    make_profile,
)
from tests.jobs.test_processor import _seed_candidate

WEIGHTS = ScoringWeights(required_skills=0.40, preferred_skills=0.15, experience=0.20, education=0.10, role_relevance=0.15)

CLEAN_MATCHING_JOB_ANALYSIS = {
    "job_title": "Backend Engineer",
    "company": "Acme Robotics",
    "location": "Remote, India",
    "employment_type": "Full-time",
    "experience_level": "Entry level, fresher welcome",
    "required_skills": ["Python", "FastAPI"],
    "preferred_skills": ["Docker"],
    "responsibilities": ["Build backend services"],
    "qualifications": [],
    "education_requirements": [],
    "keywords": ["python", "backend"],
}

CGPA_KNOCKOUT_JOB_ANALYSIS = {
    **CLEAN_MATCHING_JOB_ANALYSIS,
    "education_requirements": ["Minimum CGPA 9.0 required"],
}


def _json_handler(payload: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(payload)})

    return handler


def make_matching_service(resume_payload: dict = VALID_RESUME_ASSESSMENT) -> JobMatchingService:
    client = make_ollama_client(_json_handler(resume_payload))
    resume_matcher = ResumeMatcher(client, WEIGHTS)
    return JobMatchingService(resume_matcher, CandidateContextService(), CandidateAvailabilityService())


def make_gated_processor(
    browser_service, settings, storage, job_analysis_payload, matching_service=None, company_discovery_service=None,
):
    job_client = make_ollama_client(_json_handler(job_analysis_payload))
    resume_assessment_client = make_ollama_client(_json_handler(VALID_RESUME_ASSESSMENT))
    from app.agents.services.job_analyzer import JobAnalyzer
    from app.jobs.job_extractor import JobDescriptionExtractor

    return JobProcessor(
        browser_service,
        JobAnalyzer(job_client),
        ResumeMatcher(resume_assessment_client, WEIGHTS),  # used by _select_resume, after the gate
        JobDescriptionExtractor(),
        storage,
        settings,
        matching_service=matching_service or make_matching_service(),
        context_service=CandidateContextService(),
        company_discovery_service=company_discovery_service,
    )


async def _seed_strong_candidate(db_session, storage, cgpa: float | None = None):
    profile = make_profile(
        first_name="Ada", last_name="Lovelace", email="ada@example.com", phone="+1-555-0100",
        preferred_roles=["Backend Engineer"],
    )
    db_session.add(profile)
    db_session.add(EducationEntry(id=uuid.uuid4(), institution="MIT", degree="BS Computer Science", cgpa=cgpa))
    db_session.add(ExperienceEntry(
        id=uuid.uuid4(), experience_type=ExperienceType.FULL_TIME, company="PriorCo",
        title="Backend Engineer", start_date="2023", end_date="2025",
    ))
    for name in ("Python", "FastAPI", "Docker"):
        db_session.add(Skill(id=uuid.uuid4(), name=name, category=None))
    await db_session.flush()
    resume = await resume_service.upload_resume(
        db_session, storage,
        ResumeUpload(filename="ada_resume.pdf", content=make_minimal_pdf("Ada Lovelace - Python FastAPI Docker Backend Engineer")),
    )
    return profile, resume


# --------------------------------------------------------------------
# Gate: proceeds / blocks
# --------------------------------------------------------------------

async def test_strong_match_proceeds_automatically_no_pause(db_session, browser_manager, storage, fixture_server_url):
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings, allowed_consent_declarations=["i certify that the information provided is accurate."])
    processor = make_gated_processor(browser_service, settings, storage, CLEAN_MATCHING_JOB_ANALYSIS)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    assert item.human_review_reason is None or "recommendation" not in (item.human_review_reason or "").lower()
    await browser_service.close(item.browser_session_id)


async def test_poor_match_blocks_automatic_application_no_application_record(
    db_session, browser_manager, storage, fixture_server_url
):
    """A bare-profile candidate (no skills/roles/experience on file)
    against a job requiring skills/experience it doesn't have must be
    blocked BEFORE resume selection/filling - and must never create a
    JobApplication record, since no application work happened."""
    await _seed_candidate(db_session, storage)  # bare profile - see tests/jobs/test_processor.py
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    # Default VALID_JOB_ANALYSIS_EXTRACTION-equivalent (from conftest) has a
    # "2+ years experience" qualification the bare candidate cannot meet.
    from tests.jobs.conftest import VALID_JOB_ANALYSIS_EXTRACTION
    processor = make_gated_processor(browser_service, settings, storage, VALID_JOB_ANALYSIS_EXTRACTION)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.selected_resume_id is None
    assert "recommendation" in item.human_review_reason.lower()
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application is None


async def test_knockout_cgpa_failure_blocks_automatic_application(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_strong_candidate(db_session, storage, cgpa=6.0)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_gated_processor(browser_service, settings, storage, CGPA_KNOCKOUT_JOB_ANALYSIS)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.selected_resume_id is None
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application is None


GOOD_NOT_STRONG_JOB_ANALYSIS = {
    **CLEAN_MATCHING_JOB_ANALYSIS, "required_skills": ["Kubernetes", "Golang"], "preferred_skills": ["Docker"],
}


async def test_good_match_proceeds_at_default_threshold(db_session, browser_manager, storage, fixture_server_url):
    """A job requiring skills the candidate doesn't have (Kubernetes,
    Golang) - while role/employment-type/work-mode/availability all
    still match - lands in the good_match band, not strong_match, and
    proceeds at the default ('good_match') minimum."""
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(
        browser_manager, settings, allowed_consent_declarations=["i certify that the information provided is accurate."],
    )
    processor = make_gated_processor(browser_service, settings, storage, GOOD_NOT_STRONG_JOB_ANALYSIS)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    await browser_service.close(item.browser_session_id)


async def test_configured_minimum_recommendation_can_require_strong_match_only(
    db_session, browser_manager, storage, fixture_server_url
):
    """The SAME good_match-tier job as above is blocked once the
    configured minimum is raised to strong_match."""
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False, auto_apply_minimum_recommendation="strong_match")
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_gated_processor(browser_service, settings, storage, GOOD_NOT_STRONG_JOB_ANALYSIS)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert "strong_match" in item.human_review_reason.lower()


# --------------------------------------------------------------------
# Gate is a no-op when matching_service is not configured (backward compat)
# --------------------------------------------------------------------

async def test_gate_is_noop_without_matching_service_configured(db_session, browser_manager, storage, fixture_server_url):
    from tests.jobs.conftest import make_job_processor

    await _seed_candidate(db_session, storage)  # bare profile - would fail the gate if active
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(
        browser_manager, settings, allowed_consent_declarations=["i certify that the information provided is accurate."],
    )
    processor = make_job_processor(browser_service, settings, storage)  # no matching_service -> gate off

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    await browser_service.close(item.browser_session_id)


# --------------------------------------------------------------------
# Company discovery fallback
# --------------------------------------------------------------------

class _FakeCompanyDiscoveryService:
    """A minimal test double implementing CompanyDiscoveryService's
    public discover() shape - avoids real browser/HTTP discovery calls in
    a unit-level test of JobProcessor's own decision logic, which is what
    this test targets (not CompanyDiscoveryService itself - see
    tests/discovery/* for that)."""

    def __init__(self, result: CompanyDiscoveryResult):
        self._result = result

    async def discover(self, db, company_name, chosen_domain=None, force_refresh=False):
        return self._result


async def test_company_discovery_fallback_queues_single_matching_role(db_session, browser_manager, storage, fixture_server_url):
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.COMPANY, value="Acme Robotics"))

    discovered = DiscoveredJob(
        title="Backend Engineer", location="Remote", employment_type="Full-time",
        job_url=f"{fixture_server_url}/job_posting_with_json_ld.html", application_url=None, source="official_site",
    )
    fake_discovery = _FakeCompanyDiscoveryService(
        CompanyDiscoveryResult(
            company_name="Acme Robotics", official_domain="acmerobotics.example",
            careers_url="https://acmerobotics.example/careers", career_source_type="official_site",
            confidence=0.95, discovered_jobs=[discovered], requires_human_review=False,
        )
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_gated_processor(
        browser_service, settings, storage, CLEAN_MATCHING_JOB_ANALYSIS, company_discovery_service=fake_discovery,
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.SKIPPED
    assert item.role_title == "Backend Engineer"
    from app.db.repositories import job_queue_repository
    all_items = await job_queue_repository.list_all(db_session)
    urls = [i.input_value for i in all_items]
    assert f"{fixture_server_url}/job_posting_with_json_ld.html" in urls


async def test_company_discovery_fallback_ambiguous_multiple_matches_pauses(db_session, browser_manager, storage, fixture_server_url):
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.COMPANY, value="Acme Robotics"))

    jobs = [
        DiscoveredJob(title="Backend Engineer I", location="Remote", employment_type="Full-time", job_url="https://acmerobotics.example/jobs/1", application_url=None, source="official_site"),
        DiscoveredJob(title="Backend Engineer II", location="Remote", employment_type="Full-time", job_url="https://acmerobotics.example/jobs/2", application_url=None, source="official_site"),
    ]
    fake_discovery = _FakeCompanyDiscoveryService(
        CompanyDiscoveryResult(
            company_name="Acme Robotics", official_domain="acmerobotics.example",
            careers_url="https://acmerobotics.example/careers", career_source_type="official_site",
            confidence=0.95, discovered_jobs=jobs, requires_human_review=False,
        )
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_gated_processor(
        browser_service, settings, storage, CLEAN_MATCHING_JOB_ANALYSIS, company_discovery_service=fake_discovery,
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.COMPANY_DISCOVERY_REQUIRED
    assert "ambiguous" in item.human_review_reason.lower() or "too ambiguous" in item.human_review_reason.lower()


async def test_company_discovery_fallback_requiring_human_review_pauses(db_session, browser_manager, storage):
    await _seed_strong_candidate(db_session, storage)
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.COMPANY, value="Ambiguous Co"))

    fake_discovery = _FakeCompanyDiscoveryService(
        CompanyDiscoveryResult(
            company_name="Ambiguous Co", requires_human_review=True,
            review_reason="Could not confidently verify the official domain.",
        )
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_gated_processor(
        browser_service, settings, storage, CLEAN_MATCHING_JOB_ANALYSIS, company_discovery_service=fake_discovery,
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.COMPANY_DISCOVERY_REQUIRED
    assert "verify" in item.human_review_reason.lower()


# --------------------------------------------------------------------
# Security: no sensitive data in the pause reason / match cache
# --------------------------------------------------------------------

async def test_gate_pause_reason_never_exposes_sensitive_profile_fields(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    from tests.jobs.conftest import VALID_JOB_ANALYSIS_EXTRACTION
    processor = make_gated_processor(browser_service, settings, storage, VALID_JOB_ANALYSIS_EXTRACTION)

    item = await processor.process_next(db_session)

    reason = item.human_review_reason or ""
    for forbidden in ("555-0100", "ada@example.com", "password", "token", "access_token"):
        assert forbidden not in reason
