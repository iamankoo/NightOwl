"""Shared fixtures for the Playwright browser-engine test suite.

Deliberately does not depend on any live external website: the fixture
HTML files under tests/browser/fixtures/ are served over real local HTTP
(via http.server.ThreadingHTTPServer in a background thread) so tests
exercise open_url()'s actual http/https-only validation path rather than
bypassing it with file://.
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
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.manager import BrowserManager
from app.browser.page_inspector import PageInspector
from app.core.config import Settings
from app.models.candidate_profile import CandidateProfile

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
    )


@pytest_asyncio.fixture
async def browser_manager(browser_settings):
    manager = BrowserManager(browser_settings)
    yield manager
    await manager.shutdown()


@pytest.fixture
def page_inspector() -> PageInspector:
    return PageInspector()


@pytest.fixture
def form_detector() -> FormDetector:
    return FormDetector()


@pytest.fixture
def form_filler() -> FormFiller:
    return FormFiller()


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


def make_field_mapper(handler) -> FieldMapper:
    """A FieldMapper wired to a QuestionAnswerer whose Ollama calls are
    intercepted by `handler` (an httpx.MockTransport handler) - no live
    Ollama server is ever required for these tests."""
    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    analyzer = JobAnalyzer(client)
    answerer = QuestionAnswerer(OllamaAnswerProvider(client), analyzer)
    return FieldMapper(answerer)


def refusing_handler(request: httpx.Request) -> httpx.Response:
    """For tests that assert NO deterministic field ever reaches Ollama.
    Not usable with the full application_form.html fixture (it has a
    free-text project_essay field that always routes through
    QuestionAnswerer) - use human_review_handler for those instead."""
    raise AssertionError("Ollama should not be called for this question")


def human_review_handler(request: httpx.Request) -> httpx.Response:
    """A lenient stand-in Ollama response: self-reports insufficient
    information, so QuestionAnswerer correctly routes to human review
    instead of fabricating an answer. Used by tests that aren't
    specifically exercising the QuestionAnswerer/Ollama integration but
    still call fill() on the full fixture (which includes a free-text
    field that always reaches QuestionAnswerer)."""
    draft = {
        "answer": "",
        "confidence": 0.0,
        "has_sufficient_information": False,
        "reason": "Not enough candidate information on file to answer this.",
    }
    return httpx.Response(200, json={"response": json.dumps(draft)})
