"""End-to-end JobProcessor + Gmail integration test: an application page
that gates behind an email-verification prompt before showing the real
form. Real Chromium, real MySQL (rolled back), FakeGmailProvider (no
real Gmail account) - proves NightOwl resolves the prompt automatically
via Gmail search and CONTINUES IN THE SAME BROWSER SESSION rather than
restarting the application.
"""
import uuid
from datetime import datetime
from urllib.parse import urlparse

from app.core.config import Settings
from app.gmail.application_verification_service import (
    ApplicationEmailVerificationService,
)
from app.jobs import queue_service
from app.jobs.job_extractor import JobDescriptionExtractor
from app.jobs.processor import JobProcessor
from app.jobs.schemas import QueueItemInput
from app.models.education import EducationEntry
from app.models.job_queue_item import QueueInputType, QueueStatus
from app.services import resume_service
from app.services.resume_service import ResumeUpload
from tests.gmail.conftest import FakeGmailProvider, make_message
from tests.helpers import make_minimal_pdf
from tests.jobs.conftest import (
    VALID_JOB_ANALYSIS_EXTRACTION,
    VALID_RESUME_ASSESSMENT,
    json_generate_handler,
    make_browser_service,
    make_ollama_client,
)


async def _seed_candidate(db_session, storage):
    from tests.jobs.conftest import make_profile

    profile = make_profile(first_name="Ada", last_name="Lovelace", email="ada@example.com", phone="+1-555-0100")
    db_session.add(profile)
    db_session.add(EducationEntry(id=uuid.uuid4(), institution="MIT", degree="BS Computer Science"))
    await db_session.flush()

    resume = await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(filename="ada_resume.pdf", content=make_minimal_pdf("Ada Lovelace - Python FastAPI Backend Engineer")),
    )
    return profile, resume


class _FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_processor_with_gmail(browser_service, settings, storage, gmail_provider: FakeGmailProvider):
    from app.agents.services.job_analyzer import JobAnalyzer
    from app.agents.services.resume_matcher import ResumeMatcher
    from app.agents.services.scoring import ScoringWeights

    job_client = make_ollama_client(json_generate_handler(VALID_JOB_ANALYSIS_EXTRACTION))
    resume_client = make_ollama_client(json_generate_handler(VALID_RESUME_ASSESSMENT))
    job_analyzer = JobAnalyzer(job_client)
    resume_matcher = ResumeMatcher(
        resume_client,
        ScoringWeights(required_skills=0.40, preferred_skills=0.15, experience=0.20, education=0.10, role_relevance=0.15),
    )
    extractor = JobDescriptionExtractor()

    clock = _FakeClock()

    async def instant_sleep(seconds: float) -> None:
        clock.advance(seconds)

    email_service = ApplicationEmailVerificationService(
        gmail_provider, settings, sleep_fn=instant_sleep, clock_fn=clock
    )
    return JobProcessor(
        browser_service, job_analyzer, resume_matcher, extractor, storage, settings, email_verification_service=email_service
    )


async def test_email_verification_gate_is_resolved_automatically_and_processing_continues(
    db_session, browser_manager, browser_settings, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_with_email_gate.html")
    )

    sender_host = urlparse(fixture_server_url).netloc.split(":")[0]
    gmail_provider = FakeGmailProvider()
    gmail_provider.add(
        make_message(
            "m1", f"no-reply@{sender_host}", "Verify your email",
            "Your verification code is 741852.", datetime.utcnow(),
        )
    )

    settings = Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_max_wait_seconds=5.0,
        gmail_poll_interval_seconds=0.1,
        gmail_max_message_age_minutes=60,
    )
    browser_service = make_browser_service(browser_manager, browser_settings, allowed_consent_declarations=[])
    processor = make_processor_with_gmail(browser_service, settings, storage, gmail_provider)

    item = await processor.process_next(db_session)

    assert item is not None
    # The email-verification prompt was resolved automatically (OTP
    # entered, gate cleared) and processing continued onto the real
    # application form in the SAME session - never restarted, never
    # left permanently stuck at WAITING_FOR_EMAIL_VERIFICATION.
    assert item.status != QueueStatus.WAITING_FOR_EMAIL_VERIFICATION
    assert item.company_name == "Acme Robotics"
    assert item.role_title == "Backend Engineer"
    assert item.email_verification_status is not None


async def test_email_verification_gate_pauses_for_human_when_gmail_finds_nothing(
    db_session, browser_manager, browser_settings, storage, fixture_server_url
):
    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_with_email_gate.html")
    )

    gmail_provider = FakeGmailProvider()  # empty mailbox

    settings = Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_max_wait_seconds=1.0,
        gmail_poll_interval_seconds=0.1,
    )
    browser_service = make_browser_service(browser_manager, browser_settings, allowed_consent_declarations=[])
    processor = make_processor_with_gmail(browser_service, settings, storage, gmail_provider)

    item = await processor.process_next(db_session)

    assert item is not None
    assert item.status == QueueStatus.WAITING_FOR_EMAIL_VERIFICATION
    assert item.human_review_reason is not None


async def test_email_verification_pause_with_no_gmail_service_configured(
    db_session, browser_manager, browser_settings, storage, fixture_server_url
):
    from tests.jobs.conftest import make_job_processor

    await _seed_candidate(db_session, storage)
    await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value=f"{fixture_server_url}/job_with_email_gate.html")
    )

    settings = Settings(database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl")
    browser_service = make_browser_service(browser_manager, browser_settings, allowed_consent_declarations=[])
    processor = make_job_processor(browser_service, settings, storage)  # no email_verification_service at all

    item = await processor.process_next(db_session)

    assert item is not None
    assert item.status == QueueStatus.WAITING_FOR_EMAIL_VERIFICATION
    assert "Gmail is not configured" in (item.human_review_reason or "")
