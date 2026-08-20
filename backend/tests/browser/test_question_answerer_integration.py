"""Scenarios 18-19: the textarea/free-text question ("Describe a project
relevant to this position") is routed through the EXISTING Phase 4
QuestionAnswerer (via dependency injection - an httpx.MockTransport
standing in for Ollama, never a live server), and a low-information
answer correctly pauses for human review instead of being filled."""
import json
import uuid

import httpx

from app.browser.browser_service import BrowserService, SessionStore
from app.core.config import get_settings
from app.models.candidate_profile import CandidateProfile
from app.models.project import Project
from tests.browser.conftest import make_field_mapper


def _ollama_response(draft: dict) -> httpx.Response:
    return httpx.Response(200, json={"response": json.dumps(draft)})


async def test_textarea_question_is_answered_via_question_answerer(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = CandidateProfile(id=uuid.uuid4(), first_name="Ada", last_name="Lovelace")
    db_session.add(profile)
    db_session.add(
        Project(
            id=uuid.uuid4(),
            name="NightOwl",
            description="A local AI job-application assistant.",
            technologies=["Python", "FastAPI"],
        )
    )
    await db_session.flush()

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        draft = {
            "answer": "I built NightOwl, a local AI job-application assistant using Python and FastAPI.",
            "confidence": 0.9,
            "has_sufficient_information": True,
            "reason": None,
        }
        return _ollama_response(draft)

    mapper = make_field_mapper(handler)
    service = BrowserService(browser_manager, page_inspector, form_detector, mapper, form_filler, SessionStore(), get_settings())
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    assert calls, "QuestionAnswerer should have called Ollama exactly once for the free-text question"
    essay = next(f for f in filled if f.id == "project_essay")
    assert "NightOwl" in essay.resolved_value
    assert essay.source == "llm"
    assert essay.requires_human_review is False

    live_value = await session.page.input_value("#project_essay")
    assert "NightOwl" in live_value

    await service.close(session.session_id)


async def test_insufficient_information_pauses_for_human_review_and_is_not_filled(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = CandidateProfile(id=uuid.uuid4(), first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    def handler(request: httpx.Request) -> httpx.Response:
        draft = {
            "answer": "",
            "confidence": 0.1,
            "has_sufficient_information": False,
            "reason": "No project experience is on file to describe.",
        }
        return _ollama_response(draft)

    mapper = make_field_mapper(handler)
    service = BrowserService(browser_manager, page_inspector, form_detector, mapper, form_filler, SessionStore(), get_settings())
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    essay = next(f for f in filled + skipped if f.id == "project_essay")
    assert essay.requires_human_review is True
    assert essay.filled is False
    assert any("project experience" in (e.reason or "") for e in session.intervention_events)

    live_value = await session.page.input_value("#project_essay")
    assert live_value == ""

    await service.close(session.session_id)
