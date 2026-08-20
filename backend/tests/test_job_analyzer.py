import json

import httpx
import pytest

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError, OllamaInvalidResponseError
from app.agents.services.job_analyzer import JobAnalyzer


def analyzer_with(handler) -> JobAnalyzer:
    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    return JobAnalyzer(client)


async def test_analyze_returns_valid_job_analysis():
    extraction = {
        "job_title": "Senior Backend Engineer",
        "company": "Acme Corp",
        "location": "Remote",
        "employment_type": "Full-time",
        "experience_level": "Senior",
        "required_skills": ["Python", "PostgreSQL"],
        "preferred_skills": ["Kubernetes"],
        "responsibilities": ["Build APIs"],
        "qualifications": ["5+ years experience"],
        "education_requirements": ["Bachelor's degree"],
        "keywords": ["backend", "api"],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(extraction)})

    analyzer = analyzer_with(handler)
    description = "We are hiring a Senior Backend Engineer at Acme Corp..."
    result = await analyzer.analyze(description)

    assert result.job_title == "Senior Backend Engineer"
    assert result.company == "Acme Corp"
    assert result.required_skills == ["Python", "PostgreSQL"]
    # raw_description is the verbatim input, not model-generated
    assert result.raw_description == description


async def test_analyze_leaves_missing_fields_null_not_invented():
    extraction = {
        "job_title": "Software Engineer",
        "company": None,
        "location": None,
        "employment_type": None,
        "experience_level": None,
        "required_skills": [],
        "preferred_skills": [],
        "responsibilities": [],
        "qualifications": [],
        "education_requirements": [],
        "keywords": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(extraction)})

    analyzer = analyzer_with(handler)
    result = await analyzer.analyze("Short job post with no company or location mentioned.")

    assert result.company is None
    assert result.location is None
    assert result.experience_level is None
    assert result.required_skills == []


async def test_analyze_raises_on_malformed_model_output():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": "not json at all"})

    analyzer = analyzer_with(handler)
    with pytest.raises(OllamaInvalidResponseError):
        await analyzer.analyze("Some job description")


async def test_analyze_raises_when_output_fails_schema_validation():
    # required_skills should be a list of strings, not a single string
    bad_extraction = {"job_title": "X", "required_skills": "Python"}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(bad_extraction)})

    analyzer = analyzer_with(handler)
    with pytest.raises(AIOutputValidationError):
        await analyzer.analyze("Some job description")


async def test_analyze_rejects_empty_description():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called for an empty description")

    analyzer = analyzer_with(handler)
    with pytest.raises(ValueError):
        await analyzer.analyze("   ")
