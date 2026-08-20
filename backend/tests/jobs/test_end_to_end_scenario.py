"""Phase 6F: one complete, local-fixture-based end-to-end scenario tying
together every phase's integration surface in a single realistic run:

    Job discovery (documented simplification - see below)
      -> Queue -> Job extraction -> Job analysis -> Resume matching
      -> Application page -> Candidate data resolution -> Question
         resolution -> Form filling (date / checkbox / radio / select /
         autocomplete) -> Resume upload -> Email verification gate
      -> Submission -> Application record -> WhatsApp notification

Real Chromium (via BrowserManager), a real local HTTP fixture server
(never a live company website), real MySQL (rolled back per test), and
fake AI/Gmail/WhatsApp backends (httpx.MockTransport / FakeGmailProvider /
FakeWhatsAppProvider) - never a live Ollama/ChatGPT/Gmail/WhatsApp
account, per this project's standing testing rules.

Job discovery simplification: Phase 6B's CompanyDiscoveryService verifies
a company's official domain and lists its jobs from a real (or
fixture-server) careers page - that machinery is already covered by its
own dedicated test suite (tests/discovery/). Re-driving a full discovery
pass here would mean this test asserts nothing that suite doesn't already
prove, while adding an extra layer of fixture-server plumbing. Instead,
this test queues the job URL directly - exactly the URL a discovery pass
against a fixture careers page would have handed to the queue - and
focuses this test's real coverage on Phase 6A/6C/6D-adjacent/6E's actual
integration surface (queue -> submission -> notification), which is not
otherwise exercised end-to-end in one place.
"""
import uuid

from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.core.config import Settings, get_settings
from app.db.repositories import application_notification_repository, job_application_repository
from app.gmail.application_verification_service import ApplicationEmailVerificationService
from app.jobs import queue_service
from app.jobs.job_extractor import JobDescriptionExtractor
from app.jobs.processor import JobProcessor
from app.jobs.schemas import QueueItemInput
from app.models.application_notification import NotificationChannel, NotificationStatus, NotificationType
from app.models.education import EducationEntry
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import QueueInputType, QueueStatus
from app.models.skill import Skill
from app.whatsapp.notification_service import WhatsAppNotificationService
from tests.gmail.conftest import FakeGmailProvider, make_message
from tests.helpers import make_minimal_pdf
from tests.jobs.conftest import (
    VALID_JOB_ANALYSIS_EXTRACTION,
    VALID_RESUME_ASSESSMENT,
    json_generate_handler,
    make_browser_service,
    make_ollama_client,
    make_profile,
)
from tests.jobs.test_processor import ALLOWED_CERTIFY_DECLARATION
from tests.whatsapp.conftest import FakeWhatsAppProvider
from datetime import datetime
from urllib.parse import urlparse

import pytest
from sqlalchemy import delete

from app.models.job_queue_item import JobQueueItem
from app.services import resume_service
from app.services.resume_service import ResumeUpload


@pytest.fixture(autouse=True)
async def _isolate_from_stale_queue_items(db_session):
    """The shared dev MySQL database has genuinely pre-existing, stale
    PENDING job_queue_items left over from earlier manual/exploratory
    testing (job_url=None, company_name=None - never real candidate
    data). find_next_pending() orders by `sequence` (oldest first), so
    without this, processor.process_next() in this test would pick up one
    of those stale rows instead of the item this test just queued.
    Deleting them here happens INSIDE this test's own savepoint
    transaction (see conftest.py::db_session), so it's rolled back
    afterward and never actually touches the real database - the same
    isolation pattern already used in tests/outreach/test_availability_service.py.
    """
    await db_session.execute(delete(JobQueueItem))


async def _seed_candidate(db_session, storage):
    """A candidate profile with an exact, deterministic answer for every
    field type in the e2e_full_pipeline.html fixture - relocation
    (checkbox), work authorization (radio), country (select), city
    (autocomplete), and immediate availability (date) - so this test
    genuinely exercises the "resolved from database, never guessed"
    contract rather than accidentally falling through to human review."""
    profile = make_profile(
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        phone="+1-555-0100",
        relocation_preference="yes",
        work_authorization="Yes",
        country="India",
        city="New Delhi",
        immediate_joiner=True,
    )
    db_session.add(profile)
    db_session.add(EducationEntry(id=uuid.uuid4(), institution="MIT", degree="BS Computer Science"))
    db_session.add(Skill(id=uuid.uuid4(), name="Python", category="Programming Language"))
    db_session.add(Skill(id=uuid.uuid4(), name="FastAPI", category="Framework"))
    await db_session.flush()

    resume = await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(
            filename="ada_backend_resume.pdf",
            content=make_minimal_pdf("Ada Lovelace - Python FastAPI Backend Engineer"),
        ),
    )
    return profile, resume


def _make_full_processor(
    browser_service, settings: Settings, storage, gmail_provider: FakeGmailProvider, whatsapp_provider: FakeWhatsAppProvider
) -> JobProcessor:
    """Wires JobProcessor with BOTH the email-verification leg (Phase 6C)
    and the WhatsApp-notification leg (Phase 6E) at once - neither
    existing test helper (tests/jobs/conftest.py::make_job_processor,
    tests/gmail/test_processor_email_verification.py::make_processor_with_gmail)
    does both, and this test needs both in a single pipeline run."""
    job_client = make_ollama_client(json_generate_handler(VALID_JOB_ANALYSIS_EXTRACTION))
    resume_client = make_ollama_client(json_generate_handler(VALID_RESUME_ASSESSMENT))
    job_analyzer = JobAnalyzer(job_client)
    resume_matcher = ResumeMatcher(
        resume_client,
        ScoringWeights(required_skills=0.40, preferred_skills=0.15, experience=0.20, education=0.10, role_relevance=0.15),
    )
    extractor = JobDescriptionExtractor()
    email_service = ApplicationEmailVerificationService(gmail_provider, settings)
    whatsapp_service = WhatsAppNotificationService(whatsapp_provider, settings)
    return JobProcessor(
        browser_service,
        job_analyzer,
        resume_matcher,
        extractor,
        storage,
        settings,
        email_verification_service=email_service,
        whatsapp_notification_service=whatsapp_service,
    )


async def test_full_pipeline_queue_to_whatsapp_notification(
    db_session, browser_manager, storage, fixture_server_url
):
    """The Phase 6F end-to-end scenario: queue -> extraction -> analysis
    -> resume match -> rich form fill (date/checkbox/radio/select/
    autocomplete) -> resume upload -> email-verification gate resolved
    automatically -> submission confirmed -> application record ->
    exactly one WhatsApp notification. Every leg is asserted, not just
    the final status.
    """
    profile, resume = await _seed_candidate(db_session, storage)
    # Captured now, before processor.process_next()'s many internal
    # commits expire `resume`'s attributes (SQLAlchemy's default
    # expire_on_commit=True expires every already-loaded object in the
    # session on every commit, not just the one being saved - see the
    # ordering notes in app/jobs/processor.py::_submit and
    # app/whatsapp/notification_service.py::deliver_pending for the same
    # rule applied in application code).
    resume_id = resume.id
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/e2e_full_pipeline.html"),
    )

    sender_host = urlparse(fixture_server_url).netloc.split(":")[0]
    gmail_provider = FakeGmailProvider()
    gmail_provider.add(
        make_message(
            "m1", f"no-reply@{sender_host}", "Verify your email",
            "Your verification code is 258147.", datetime.utcnow(),
        )
    )
    whatsapp_provider = FakeWhatsAppProvider(connected=True)

    settings = Settings(
        database_url=get_settings().database_url,
        auto_submit=True,
        gmail_max_wait_seconds=5.0,
        gmail_poll_interval_seconds=0.1,
        gmail_max_message_age_minutes=60,
        whatsapp_enabled=True,
        whatsapp_auto_notify=True,
        whatsapp_notification_number="+919876500000",
        whatsapp_default_country_code="91",
    )
    browser_service = make_browser_service(
        browser_manager, settings, allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION
    )
    processor = _make_full_processor(browser_service, settings, storage, gmail_provider, whatsapp_provider)

    item = await processor.process_next(db_session)
    print("DEBUG status=", item.status, "error=", item.error_message, "human_review=", item.human_review_reason)

    # --- Job discovery / queue / extraction -------------------------------
    assert item is not None
    assert item.company_name == "Nova Systems"
    assert item.role_title == "Backend Engineer"
    assert item.job_description and "FastAPI" in item.job_description
    assert item.source is not None  # JSON-LD structured-data extraction, never AI

    # --- Job analysis / resume matching (real Ollama-mocked calls, real
    # deterministic skill-coverage scoring) --------------------------------
    assert item.selected_resume_id == resume_id
    assert item.match_score is not None and item.match_score > 0
    assert item.match_reasoning is not None

    # --- Email-verification gate was hit AND resolved automatically,
    # never left permanently stuck, never restarted the application ------
    assert item.email_verification_status is not None
    assert gmail_provider.search_call_count > 0

    # --- Rich form fill + submission ---------------------------------------
    # Reaching SUBMITTED (not WAITING_FOR_HUMAN) is itself proof every
    # required field - including the date/checkbox/radio/select/
    # autocomplete controls - resolved deterministically: JobProcessor._apply
    # pauses for human review on ANY unresolved required field before ever
    # reaching submission (see app/jobs/processor.py::_apply's
    # review_pending check) - it does not proceed by accident.
    assert item.status == QueueStatus.SUBMITTED
    assert item.completed_at is not None

    # --- Application record -------------------------------------------------
    application = await job_application_repository.get_by_queue_item(db_session, item.id)
    assert application.status == ApplicationStatus.SUBMITTED
    assert application.submission_confirmed is True
    assert application.confirmation_text is not None
    assert application.resume_id == resume_id
    assert application.resume_name == "ada_backend_resume.pdf"
    assert application.company_name == "Nova Systems"
    assert application.role_title == "Backend Engineer"

    # --- WhatsApp notification -----------------------------------------------
    assert whatsapp_provider.send_call_count == 1
    sent_to, sent_text = whatsapp_provider.sent_messages[0]
    assert sent_to == "919876500000"  # the ONE configured recipient, never guessed
    assert "Nova Systems" in sent_text
    assert "Backend Engineer" in sent_text
    assert "ada_backend_resume.pdf" in sent_text  # the ACTUAL resume used, never a different one

    notification = await application_notification_repository.get_by_queue_item(
        db_session, item.id, NotificationChannel.WHATSAPP, NotificationType.APPLICATION_SUBMITTED
    )
    assert notification is not None
    assert notification.status == NotificationStatus.SENT

    # Re-running the notification for the SAME application must never
    # send a second WhatsApp message (Phase 6E duplicate protection),
    # proven directly here rather than only in isolation elsewhere.
    whatsapp_service = WhatsAppNotificationService(whatsapp_provider, settings)
    await whatsapp_service.notify_application_submitted(db_session, application)
    assert whatsapp_provider.send_call_count == 1

    await browser_service.close(item.browser_session_id)


async def test_deterministic_fields_never_invoke_ai(db_session, browser_manager, storage, fixture_server_url):
    """Phase 6F spec section 6: every field in e2e_full_pipeline.html's
    application form (name/email/date/checkbox/radio/select/autocomplete)
    is resolvable from database/profile data alone - none of them should
    ever reach the ChatGPT/Ollama contextual-answer step. A `refusing_handler`
    -backed QuestionAnswerer proves this: if any field fell through to the
    LLM step, this test would fail with an AssertionError from inside the
    fake transport instead of completing normally.
    """
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/e2e_full_pipeline.html"),
    )

    gmail_provider = FakeGmailProvider()
    gmail_provider.add(
        make_message(
            "m1", f"no-reply@{urlparse(fixture_server_url).netloc.split(':')[0]}", "Verify your email",
            "Your verification code is 258147.", datetime.utcnow(),
        )
    )
    whatsapp_provider = FakeWhatsAppProvider(connected=True)
    settings = Settings(
        database_url=get_settings().database_url,
        auto_submit=True,
        gmail_max_wait_seconds=5.0,
        gmail_poll_interval_seconds=0.1,
    )
    # question_handler defaults to refusing_handler inside make_browser_service
    # - any field that fell through to the contextual-answer step would
    # raise AssertionError from within the fake Ollama/ChatGPT transport.
    browser_service = make_browser_service(
        browser_manager, settings, allowed_consent_declarations=ALLOWED_CERTIFY_DECLARATION
    )
    processor = _make_full_processor(browser_service, settings, storage, gmail_provider, whatsapp_provider)

    item = await processor.process_next(db_session)

    assert item.status == QueueStatus.SUBMITTED
    await browser_service.close(item.browser_session_id)
