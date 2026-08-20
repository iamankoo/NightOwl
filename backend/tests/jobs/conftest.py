"""Shared fixtures for the job-queue/processor test suite. Deliberately
self-contained (not importing tests/browser/conftest.py, which pytest
can't see from here anyway - it's a sibling directory, not an ancestor)
but follows the exact same patterns: a local HTML fixture server (never a
real job website), a real BrowserManager/Chromium, and an
httpx.MockTransport standing in for Ollama/ChatGPT so no live AI backend
is required.
"""
import functools
import http.server
import json
import threading
import uuid
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from app.agents.clients.ollama_client import OllamaClient
from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.manager import BrowserManager
from app.browser.page_inspector import PageInspector
from app.core.config import Settings
from app.jobs.job_extractor import JobDescriptionExtractor
from app.jobs.processor import JobProcessor
from app.models.candidate_profile import CandidateProfile
from app.services.storage import LocalStorageBackend

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def fixture_server_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIXTURES_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def browser_settings() -> Settings:
    return Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        playwright_headless=True,
        playwright_timeout_ms=10_000,
        playwright_navigation_timeout_ms=10_000,
        auto_submit=False,
    )


@pytest_asyncio.fixture
async def browser_manager(browser_settings):
    manager = BrowserManager(browser_settings)
    yield manager
    await manager.shutdown()


@pytest.fixture
def storage(tmp_path):
    return LocalStorageBackend(str(tmp_path / "resumes"))


def json_generate_handler(payload: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(payload)})

    return handler


def refusing_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError("Ollama/ChatGPT should not be called for this question")


VALID_JOB_ANALYSIS_EXTRACTION = {
    "job_title": "Backend Engineer",
    "company": "Acme Robotics",
    "location": "Remote",
    "employment_type": "Full-time",
    "experience_level": "Mid-level",
    "required_skills": ["Python", "FastAPI"],
    "preferred_skills": ["Docker"],
    "responsibilities": ["Build backend services"],
    "qualifications": ["2+ years experience"],
    "education_requirements": [],
    "keywords": ["python", "backend"],
}

VALID_RESUME_ASSESSMENT = {
    "experience_match_score": 0.8,
    "education_match_score": 0.7,
    "role_relevance_score": 0.8,
    "reasoning": "Strong overlap with required backend skills.",
}


def make_ollama_client(handler) -> OllamaClient:
    return OllamaClient(base_url="http://fake-ollama:11434", model="test-model", transport=httpx.MockTransport(handler))


def make_job_processor(
    browser_service: BrowserService,
    settings: Settings,
    storage,
    job_analysis_handler=None,
    resume_assessment_handler=None,
    whatsapp_notification_service=None,
) -> JobProcessor:
    """Builds a JobProcessor with real JobAnalyzer/ResumeMatcher wired to
    a fake Ollama transport (no live AI backend needed) and the real
    JobDescriptionExtractor. `storage` MUST be the same StorageBackend
    instance the test uploaded the candidate's resume through (see the
    `storage` fixture above) - a resume uploaded via one LocalStorageBackend
    root directory is not readable through a different one.

    `whatsapp_notification_service` defaults to None (matching every
    pre-existing caller here) - a real (Fake-provider-backed)
    WhatsAppNotificationService is only passed in by
    tests/jobs/test_processor_whatsapp_notification.py (Phase 6E)."""
    job_client = make_ollama_client(job_analysis_handler or json_generate_handler(VALID_JOB_ANALYSIS_EXTRACTION))
    resume_client = make_ollama_client(
        resume_assessment_handler or json_generate_handler(VALID_RESUME_ASSESSMENT)
    )

    job_analyzer = JobAnalyzer(job_client)
    resume_matcher = ResumeMatcher(
        resume_client,
        ScoringWeights(
            required_skills=0.40, preferred_skills=0.15, experience=0.20, education=0.10, role_relevance=0.15
        ),
    )
    extractor = JobDescriptionExtractor()
    return JobProcessor(
        browser_service,
        job_analyzer,
        resume_matcher,
        extractor,
        storage,
        settings,
        whatsapp_notification_service=whatsapp_notification_service,
    )


def make_browser_service(
    browser_manager: BrowserManager,
    settings: Settings,
    question_handler=None,
    allowed_consent_declarations: list[str] | None = None,
) -> BrowserService:
    inspector = PageInspector()
    detector = FormDetector()
    filler = FormFiller()
    client = make_ollama_client(question_handler or refusing_handler)
    answerer = QuestionAnswerer(OllamaAnswerProvider(client), JobAnalyzer(client))
    mapper = FieldMapper(answerer, allowed_consent_declarations=allowed_consent_declarations)
    return BrowserService(browser_manager, inspector, detector, mapper, filler, SessionStore(), settings)


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(
        id=uuid.uuid4(),
        first_name=None,
        middle_name=None,
        last_name=None,
        preferred_name=None,
        email=None,
        phone=None,
        gender=None,
        nationality=None,
        location=None,
        address=None,
        permanent_address=None,
        city=None,
        state=None,
        country=None,
        postal_code=None,
        github=None,
        linkedin=None,
        portfolio=None,
        leetcode=None,
        hackerrank=None,
        kaggle=None,
        preferred_roles=[],
        preferred_locations=[],
        remote_preference=None,
        relocation_preference=None,
        work_authorization=None,
        availability=None,
        earliest_joining_date=None,
        notice_period=None,
        preferred_duration=None,
        notice_period_days=None,
        notice_period_unit=None,
        immediate_joiner=None,
        preferred_start_time=None,
        expected_salary=None,
        expected_stipend=None,
        current_compensation=None,
        currency=None,
        salary_flexible=None,
        short_term_goal=None,
        long_term_goal=None,
        preferred_career_paths=[],
        areas_of_interest=[],
    )
    defaults.update(overrides)
    return CandidateProfile(**defaults)
