"""End-to-end JobProcessor tests against real local fixture pages and a
real Chromium instance - no live external job website, no live AI
backend (Ollama/ChatGPT are httpx.MockTransport-backed)."""
import uuid

from app.core.config import Settings
from app.db.repositories import job_application_repository
from app.jobs import queue_service
from app.jobs.schemas import QueueItemInput
from app.models.education import EducationEntry
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import QueueInputType, QueueStatus
from app.services import resume_service
from app.services.resume_service import ResumeUpload
from tests.helpers import make_minimal_pdf
from tests.jobs.conftest import (
    make_browser_service,
    make_job_processor,
    make_profile,
    refusing_handler,
)

ALLOWED_CERTIFY_DECLARATION = ["i certify that the information provided is accurate."]


async def _seed_candidate(db_session, storage):
    profile = make_profile(first_name="Ada", last_name="Lovelace", email="ada@example.com", phone="+1-555-0100")
    db_session.add(profile)
    db_session.add(EducationEntry(id=uuid.uuid4(), institution="MIT", degree="BS Computer Science"))
    await db_session.flush()

    resume = await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(
            filename="ada_resume.pdf",
            content=make_minimal_pdf("Ada Lovelace - Python FastAPI Docker Backend Engineer"),
        ),
    )
    return profile, resume


async def test_company_only_item_routes_to_discovery_required_when_no_discovery_service_configured(
    db_session, browser_manager, storage
):
    """Without a CompanyDiscoveryService configured (matches every
    pre-Phase-7D caller/test) the item still cannot guess a career page
    - it points the user at a direct URL or the Company Discovery panel,
    exactly as before, just with updated wording now that discovery
    itself is a real, implemented capability (see the Phase 7D gated
    test below for when a discovery service IS configured)."""
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.COMPANY, value="Microsoft"))

    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_job_processor(browser_service, settings, storage)

    processed = await processor.process_next(db_session)

    assert processed.status == QueueStatus.COMPANY_DISCOVERY_REQUIRED
    assert processed.company_name == "Microsoft"
    assert "company discovery" in processed.human_review_reason.lower()


async def test_missing_job_info_pauses_for_human_review(db_session, browser_manager, storage, fixture_server_url):
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_missing_info.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.company_name is None
    assert item.role_title is None
    assert "company" in item.human_review_reason.lower() or "role" in item.human_review_reason.lower()


async def test_no_resumes_available_pauses_for_human_review(db_session, browser_manager, storage, fixture_server_url):
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_with_json_ld.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.selected_resume_id is None
    assert "resume" in item.human_review_reason.lower()


async def test_ambiguous_resume_match_pauses_for_human_review_never_random_pick(
    db_session, browser_manager, storage, fixture_server_url
):
    """Phase 7B section 15: if two resumes are similarly suitable for the
    job, JobProcessor must pause for a human to choose, never silently
    pick one. Both resumes here contain the exact same required/preferred
    skill text, so they score identically (margin 0 < MIN_MATCH_MARGIN)."""
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    for filename in ("resume_a.pdf", "resume_b.pdf"):
        await resume_service.upload_resume(
            db_session,
            storage,
            ResumeUpload(
                filename=filename,
                content=make_minimal_pdf("Ada Lovelace - Python FastAPI Docker Backend Engineer"),
            ),
        )

    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_with_json_ld.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.selected_resume_id is None
    assert "close match" in item.human_review_reason.lower()
    assert "choose one" in item.human_review_reason.lower()


async def test_low_confidence_resume_match_pauses_for_human_review(
    db_session, browser_manager, storage, fixture_server_url
):
    """Phase 7B section 15: a resume existing in the library is not the
    same as a SUITABLE resume - below MIN_CONFIDENT_MATCH_SCORE must still
    pause for human review rather than submitting a poor match."""
    from tests.jobs.conftest import json_generate_handler

    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(
            filename="unrelated_resume.pdf",
            content=make_minimal_pdf("Ada Lovelace - Classical Ballet and Watercolor Painting"),
        ),
    )

    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_with_json_ld.html")
    )
    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    low_assessment = {
        "experience_match_score": 0.1,
        "education_match_score": 0.1,
        "role_relevance_score": 0.1,
        "reasoning": "No overlap with the required skills.",
    }
    browser_service = make_browser_service(browser_manager, settings)
    processor = make_job_processor(
        browser_service, settings, storage,
        resume_assessment_handler=json_generate_handler(low_assessment),
    )

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.WAITING_FOR_HUMAN
    assert item.selected_resume_id is None
    assert "sufficient match confidence" in item.human_review_reason.lower()


async def test_full_pipeline_stops_at_ready_to_submit_when_auto_submit_disabled(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    # refusing_handler proves NO free-text field in this fixture reaches
    # QuestionAnswerer/ChatGPT - every field resolves deterministically.
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    assert item.company_name == "Gamma Software"
    assert item.role_title == "Frontend Engineer"
    assert item.selected_resume_id is not None
    assert item.match_score is not None and item.match_score > 0

    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application is not None
    assert application.status == ApplicationStatus.READY_TO_SUBMIT
    assert application.resume_name == "ada_resume.pdf"

    await browser_service.close(item.browser_session_id)


async def test_full_pipeline_submits_and_confirms_when_auto_submit_enabled(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_embedded_form.html"),
    )

    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=True)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.SUBMITTED
    assert item.completed_at is not None

    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    assert application.submission_confirmed is True
    assert application.confirmation_text is not None

    await browser_service.close(item.browser_session_id)


async def test_navigates_to_separate_application_link_when_no_embedded_form(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_posting_with_json_ld.html")
    )

    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(
        browser_manager, settings, question_handler=refusing_handler,
        allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION,
    )
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.READY_TO_SUBMIT
    assert item.application_url is not None
    assert "job_application_form.html" in item.application_url
    assert item.job_url != item.application_url  # job page vs application page are distinguished

    await browser_service.close(item.browser_session_id)


async def test_captcha_pauses_queue_item_and_resume_continues_same_session(
    db_session, browser_manager, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/captcha_job_posting.html")
    )

    settings = Settings(database_url="mysql+asyncmy://x", auto_submit=False)
    browser_service = make_browser_service(browser_manager, settings, question_handler=refusing_handler)
    processor = make_job_processor(browser_service, settings, storage)

    item = await processor.process_next(db_session)
    assert item.status == QueueStatus.WAITING_FOR_CAPTCHA
    first_session_id = item.browser_session_id
    assert first_session_id

    # Simulate the human solving it by navigating the SAME session's page
    # away from the CAPTCHA - resume_item must re-check live and continue
    # the SAME session, never opening a new one.
    page = browser_service.get_page(first_session_id)
    await page.goto(f"{fixture_server_url}/job_posting_missing_info.html", wait_until="domcontentloaded")

    resumed = await processor.resume_item(db_session, item.id)
    assert resumed.browser_session_id == first_session_id
    assert resumed.status == QueueStatus.WAITING_FOR_HUMAN  # missing_info page -> no company/role

    await browser_service.close(first_session_id)
