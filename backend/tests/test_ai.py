"""API-level tests for /api/ai/*. The Ollama client is swapped out via
FastAPI's dependency_overrides (same pattern as get_db/get_storage in
conftest.py), so no live Ollama server is needed.
"""
import json

import httpx

from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.api.deps import get_answer_provider, get_ollama_client
from app.main import app
from tests.helpers import make_minimal_pdf

VALID_EXTRACTION = {
    "job_title": "Backend Engineer",
    "company": "Acme",
    "location": "Remote",
    "employment_type": "Full-time",
    "experience_level": "Mid-level",
    "required_skills": ["Python", "FastAPI"],
    "preferred_skills": ["Docker"],
    "responsibilities": ["Build APIs"],
    "qualifications": [],
    "education_requirements": [],
    "keywords": [],
}

VALID_ASSESSMENT = {
    "experience_match_score": 0.8,
    "education_match_score": 1.0,
    "role_relevance_score": 0.7,
    "reasoning": "Strong overlap with required skills.",
}


def override_ollama(handler):
    """Overrides both get_ollama_client (for JobAnalyzer/ResumeMatcher/
    CoverLetterGenerator, which always use Ollama directly regardless of
    AI_PROVIDER) and get_answer_provider (so QuestionAnswerer's
    contextual-answer step also goes through this fake client, wrapped in
    the same OllamaAnswerProvider production code uses when
    AI_PROVIDER=ollama - the default is AI_PROVIDER=chatgpt_browser, so
    without this override /api/ai/answer-question would try to reach a
    real ChatGPT browser session that doesn't exist in tests)."""
    from app.agents.clients.ollama_client import OllamaClient

    fake = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: fake
    app.dependency_overrides[get_answer_provider] = lambda: OllamaAnswerProvider(fake)


def clear_ollama_override():
    app.dependency_overrides.pop(get_ollama_client, None)
    app.dependency_overrides.pop(get_answer_provider, None)


def json_generate_handler(payload: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(payload)})

    return handler


async def test_analyze_job_returns_structured_analysis(client):
    override_ollama(json_generate_handler(VALID_EXTRACTION))
    try:
        response = await client.post(
            "/api/ai/analyze-job",
            json={"job_description": "We need a backend engineer skilled in Python."},
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["job_title"] == "Backend Engineer"
    assert body["required_skills"] == ["Python", "FastAPI"]
    assert body["raw_description"] == "We need a backend engineer skilled in Python."


async def test_analyze_job_rejects_empty_description(client):
    response = await client.post("/api/ai/analyze-job", json={"job_description": "   "})
    assert response.status_code == 400


async def test_analyze_job_returns_503_when_ollama_unreachable(client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    override_ollama(handler)
    try:
        response = await client.post(
            "/api/ai/analyze-job", json={"job_description": "A job description."}
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 503


async def test_analyze_job_returns_502_on_invalid_model_output(client):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": "not json"})

    override_ollama(handler)
    try:
        response = await client.post(
            "/api/ai/analyze-job", json={"job_description": "A job description."}
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 502


async def test_match_resumes_with_no_resumes_returns_empty_results(client):
    override_ollama(json_generate_handler(VALID_EXTRACTION))
    try:
        response = await client.post(
            "/api/ai/match-resumes", json={"job_description": "A job description."}
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["results"] == []
    assert body["recommended_resume_id"] is None
    assert body["message"]


async def test_match_resumes_scores_and_recommends_uploaded_resume(client):
    # First, satisfy /api/generate for whichever prompt is sent: job
    # analysis first, then one resume-assessment call per resume.
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        # Only the resume_matching prompt template contains "Resume text:"
        if "Resume text" in body["prompt"]:
            return httpx.Response(200, json={"response": json.dumps(VALID_ASSESSMENT)})
        return httpx.Response(200, json={"response": json.dumps(VALID_EXTRACTION)})

    override_ollama(handler)
    try:
        upload = await client.post(
            "/api/resumes",
            files={
                "file": (
                    "candidate.pdf",
                    make_minimal_pdf("Experienced Python and FastAPI developer."),
                    "application/pdf",
                )
            },
        )
        assert upload.status_code == 201
        resume_id = upload.json()["id"]

        response = await client.post(
            "/api/ai/match-resumes",
            json={"job_description": "We need a backend engineer skilled in Python."},
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["resume_id"] == resume_id
    assert body["recommended_resume_id"] == resume_id
    assert "Python" in body["results"][0]["matched_required_skills"]


async def test_answer_question_deterministic_field_never_calls_ollama(client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called for a deterministic profile question")

    override_ollama(handler)
    try:
        await client.put("/api/profile", json={"email": "ada@example.com"})
        response = await client.post(
            "/api/ai/answer-question", json={"question": "What is your email?"}
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "ada@example.com"
    assert body["source"] == "profile"
    assert body["requires_human_review"] is False


async def test_candidate_context_debug_view_is_safe_and_reflects_profile(client):
    await client.put(
        "/api/profile",
        json={
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@example.com",
            "phone": "+1-555-0100",
            "expected_salary": "20 LPA",
            "preferred_roles": ["AI Engineer", "Backend Engineer"],
            "remote_preference": "flexible",
        },
    )

    response = await client.get("/api/ai/candidate-context")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ada Lovelace"
    assert body["preferred_roles"] == ["AI Engineer", "Backend Engineer"]
    assert body["accepted_work_modes"] == ["remote", "hybrid", "onsite"]
    # Never leaks sensitive fields, credentials, or raw resume text.
    raw = json.dumps(body)
    for forbidden in ("555-0100", "ada@example.com", "20 LPA", "password", "token", "access_token"):
        assert forbidden not in raw


async def test_answer_question_sensitive_requires_human_review(client):
    response = await client.post(
        "/api/ai/answer-question", json={"question": "What is your gender?"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["requires_human_review"] is True
    assert body["category"] == "sensitive"


async def test_answer_question_knockout_never_calls_ollama(client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called for a knockout question")

    override_ollama(handler)
    try:
        await client.put("/api/profile", json={"relocation_preference": "yes"})
        response = await client.post(
            "/api/ai/answer-question", json={"question": "Are you willing to relocate?"}
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["category"] == "knockout"
    assert body["answer"] == "Yes"
    assert body["requires_human_review"] is False


async def test_answer_question_response_includes_normalized_question(client):
    response = await client.post(
        "/api/ai/answer-question", json={"question": "  What is your Email??  "}
    )
    assert response.status_code == 200
    assert response.json()["normalized_question"] == "what is your email"


async def test_answer_question_contextual_uses_llm(client):
    valid_draft = {
        "answer": "I'm excited about backend engineering roles like this one.",
        "confidence": 0.9,
        "has_sufficient_information": True,
        "reason": None,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(valid_draft)})

    override_ollama(handler)
    try:
        await client.put("/api/profile", json={"first_name": "Ada"})
        response = await client.post(
            "/api/ai/answer-question",
            json={"question": "Why do you want this job?", "answer_length": "short"},
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "llm"
    assert body["answer"] == valid_draft["answer"]


async def test_answer_question_with_unknown_resume_id_returns_404(client):
    response = await client.post(
        "/api/ai/answer-question",
        json={
            "question": "What is your email?",
            "resume_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert response.status_code == 404


async def test_generate_cover_letter_missing_profile_returns_human_review_without_ollama(client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called with an empty candidate profile")

    override_ollama(handler)
    try:
        response = await client.post(
            "/api/ai/generate-cover-letter",
            json={"job_description": "We need a backend engineer."},
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["requires_human_review"] is True
    assert body["cover_letter"] == ""


async def test_generate_cover_letter_success(client):
    valid_letter = {
        "cover_letter": "Dear Hiring Team, I bring hands-on Python experience to this role.",
        "key_points_used": ["Python skill"],
        "factual_sources": ["Skill: Python"],
        "has_sufficient_information": True,
        "reason": None,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "Job title:" in body["prompt"]:
            return httpx.Response(200, json={"response": json.dumps(valid_letter)})
        return httpx.Response(200, json={"response": json.dumps(VALID_EXTRACTION)})

    override_ollama(handler)
    try:
        await client.put("/api/profile", json={"first_name": "Ada"})
        response = await client.post(
            "/api/ai/generate-cover-letter",
            json={
                "job_description": "We need a backend engineer skilled in Python.",
                "style": "technical",
                "length": "short",
            },
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["requires_human_review"] is False
    assert body["cover_letter"] == valid_letter["cover_letter"]
    assert body["word_count"] == len(valid_letter["cover_letter"].split())
    assert "Backend Engineer" in body["cover_letter_markdown"]


async def test_ai_status_reports_ollama_and_model_availability(client):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.1.0"})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "test-model"}]})
        return httpx.Response(404)

    override_ollama(handler)
    try:
        response = await client.get("/api/ai/status")
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["ollama_available"] is True
    assert body["model_available"] is True
    assert body["configured_model"] == "test-model"
