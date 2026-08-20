"""API-level tests for /api/browser/* - exercises the full FastAPI route
-> BrowserService -> Playwright stack through the real dependency
injection graph (get_browser_service et al. in app/api/deps.py), the same
way a real client of the API would. No live Ollama server or external
website is required - Ollama is swapped via dependency_overrides exactly
like tests/test_ai.py does.
"""
import json
import uuid

import httpx
import pytest_asyncio

from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.api.deps import (
    get_answer_provider,
    get_browser_manager,
    get_ollama_client,
    get_session_store,
)
from app.browser.browser_service import SessionStore
from app.browser.manager import BrowserManager
from app.core.config import get_settings
from app.main import app
from app.models.candidate_profile import CandidateProfile


@pytest_asyncio.fixture(autouse=True)
async def _fresh_browser_manager_per_test():
    """The real get_browser_manager() is a process-wide singleton (correct
    for production - uvicorn runs one persistent event loop for the app's
    whole lifetime). pytest-asyncio gives each test function its own event
    loop, which breaks a lazily-launched Playwright driver the moment a
    later test's different loop tries to reuse it - the same class of
    issue documented on tests/conftest.py's function-scoped `_engine`
    fixture for the DB engine. Overriding with a fresh manager (and a
    fresh SessionStore, so no session dict entries outlive it) per test
    keeps these API tests isolated without changing the production
    singleton design.
    """
    manager = BrowserManager(get_settings())
    store = SessionStore()
    app.dependency_overrides[get_browser_manager] = lambda: manager
    app.dependency_overrides[get_session_store] = lambda: store
    yield
    await manager.shutdown()
    app.dependency_overrides.pop(get_browser_manager, None)
    app.dependency_overrides.pop(get_session_store, None)


def override_ollama(handler):
    # Also overrides get_answer_provider: the default AI_PROVIDER is
    # chatgpt_browser (see app/core/config.py), so without this,
    # /api/browser/fill's free-text-question path would try to reach a
    # real ChatGPT browser session that doesn't exist in tests.
    from app.agents.clients.ollama_client import OllamaClient

    fake = OllamaClient(
        base_url="http://fake-ollama:11434", model="test-model", transport=httpx.MockTransport(handler)
    )
    app.dependency_overrides[get_ollama_client] = lambda: fake
    app.dependency_overrides[get_answer_provider] = lambda: OllamaAnswerProvider(fake)


def clear_ollama_override():
    app.dependency_overrides.pop(get_ollama_client, None)
    app.dependency_overrides.pop(get_answer_provider, None)


def refusing_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError("Ollama should not be called for this test")


def human_review_handler(request: httpx.Request) -> httpx.Response:
    draft = {
        "answer": "",
        "confidence": 0.0,
        "has_sufficient_information": False,
        "reason": "Not enough candidate information on file to answer this.",
    }
    return httpx.Response(200, json={"response": json.dumps(draft)})


async def test_open_rejects_invalid_url(client):
    response = await client.post("/api/browser/open", json={"url": "file:///etc/passwd"})
    assert response.status_code == 400


async def test_full_open_inspect_analyze_fill_close_flow(client, db_session, fixture_server_url):
    profile = CandidateProfile(id=uuid.uuid4(), first_name="Ada", last_name="Lovelace", email="ada@example.com")
    db_session.add(profile)
    await db_session.flush()

    override_ollama(human_review_handler)
    try:
        open_resp = await client.post(
            "/api/browser/open", json={"url": f"{fixture_server_url}/application_form.html"}
        )
        assert open_resp.status_code == 201
        session_id = open_resp.json()["session"]["session_id"]
        assert open_resp.json()["session"]["status"] == "ready"

        inspect_resp = await client.post("/api/browser/inspect", json={"session_id": session_id})
        assert inspect_resp.status_code == 200
        assert inspect_resp.json()["likely_authentication_page"] is False

        analyze_resp = await client.post("/api/browser/analyze-form", json={"session_id": session_id})
        assert analyze_resp.status_code == 200
        analyze_body = analyze_resp.json()
        assert any(f["id"] == "first_name" for f in analyze_body["fields"])
        assert len(analyze_body["final_submission_buttons"]) == 0  # page 1 has no submit button
        assert len(analyze_body["navigation_buttons"]) == 1

        fill_resp = await client.post("/api/browser/fill", json={"session_id": session_id})
        assert fill_resp.status_code == 200
        fill_body = fill_resp.json()
        filled_ids = {f["id"] for f in fill_body["filled"]}
        assert "first_name" in filled_ids

        close_resp = await client.post("/api/browser/close", json={"session_id": session_id})
        assert close_resp.status_code == 200
        assert close_resp.json()["status"] == "closed"
    finally:
        clear_ollama_override()


async def test_inspect_unknown_session_returns_404(client):
    response = await client.post("/api/browser/inspect", json={"session_id": "does-not-exist"})
    assert response.status_code == 404


async def test_analyze_form_reports_final_submission_button_on_page_two(client, fixture_server_url):
    override_ollama(refusing_handler)
    try:
        open_resp = await client.post(
            "/api/browser/open", json={"url": f"{fixture_server_url}/application_form_page2.html"}
        )
        session_id = open_resp.json()["session"]["session_id"]

        analyze_resp = await client.post("/api/browser/analyze-form", json={"session_id": session_id})
        body = analyze_resp.json()
        assert len(body["final_submission_buttons"]) == 1
        assert body["final_submission_buttons"][0]["id"] == "submit_btn"

        await client.post("/api/browser/close", json={"session_id": session_id})
    finally:
        clear_ollama_override()


async def test_captcha_page_reported_as_human_required_on_open(client, fixture_server_url):
    override_ollama(refusing_handler)
    try:
        open_resp = await client.post(
            "/api/browser/open", json={"url": f"{fixture_server_url}/captcha_page.html"}
        )
        body = open_resp.json()
        assert body["session"]["status"] == "waiting_for_captcha"
        await client.post("/api/browser/close", json={"session_id": body["session"]["session_id"]})
    finally:
        clear_ollama_override()


async def test_browser_status_reports_safe_mode_and_auto_submit_defaults(client):
    response = await client.get("/api/browser/status")
    assert response.status_code == 200
    body = response.json()
    assert body["safe_mode"] is True
    assert body["auto_submit"] is False
    assert body["ai_provider"] == "chatgpt_browser"


async def test_resume_endpoint_stays_paused_while_captcha_still_present(client, fixture_server_url):
    override_ollama(refusing_handler)
    try:
        open_resp = await client.post(
            "/api/browser/open", json={"url": f"{fixture_server_url}/captcha_page.html"}
        )
        session_id = open_resp.json()["session"]["session_id"]

        resume_resp = await client.post("/api/browser/resume", json={"session_id": session_id})
        assert resume_resp.status_code == 200
        assert resume_resp.json()["session"]["status"] == "waiting_for_captcha"

        await client.post("/api/browser/close", json={"session_id": session_id})
    finally:
        clear_ollama_override()


async def test_submit_endpoint_blocks_by_default(client, fixture_server_url):
    override_ollama(refusing_handler)
    try:
        open_resp = await client.post(
            "/api/browser/open", json={"url": f"{fixture_server_url}/auto_submit_form.html"}
        )
        session_id = open_resp.json()["session"]["session_id"]
        await client.post("/api/browser/analyze-form", json={"session_id": session_id})

        submit_resp = await client.post("/api/browser/submit", json={"session_id": session_id})
        assert submit_resp.status_code == 200
        body = submit_resp.json()
        assert body["passed"] is False
        assert body["submitted"] is False
        assert "AUTO_SUBMIT is disabled" in body["failure_reasons"][0]

        await client.post("/api/browser/close", json={"session_id": session_id})
    finally:
        clear_ollama_override()
