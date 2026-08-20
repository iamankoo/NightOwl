import json
import uuid

import httpx
import pytest

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError, OllamaUnavailableError
from app.agents.schemas.cover_letter import CoverLetterLength, CoverLetterStyle
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.cover_letter_generator import CoverLetterGenerator
from app.agents.services.job_analyzer import JobAnalyzer
from app.models.candidate_profile import CandidateProfile
from app.models.skill import Skill

JOB_EXTRACTION = {
    "job_title": "Backend Engineer",
    "company": "Acme",
    "location": "Remote",
    "employment_type": "Full-time",
    "experience_level": "Mid-level",
    "required_skills": ["Python"],
    "preferred_skills": [],
    "responsibilities": [],
    "qualifications": [],
    "education_requirements": [],
    "keywords": [],
}

VALID_LETTER_DRAFT = {
    "cover_letter": "Dear Hiring Team, I am excited to apply for the Backend Engineer role, "
    "bringing hands-on Python experience.",
    "key_points_used": ["Python skill"],
    "factual_sources": ["Skill: Python"],
    "has_sufficient_information": True,
    "reason": None,
}

INSUFFICIENT_LETTER_DRAFT = {
    "cover_letter": "",
    "key_points_used": [],
    "factual_sources": [],
    "has_sufficient_information": False,
    "reason": "No education or experience is on file to reference.",
}


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(
        id=uuid.uuid4(),
        first_name=None,
        last_name=None,
        email=None,
        phone=None,
        location=None,
        github=None,
        linkedin=None,
        portfolio=None,
        preferred_roles=[],
        preferred_locations=[],
        remote_preference=None,
        relocation_preference=None,
        work_authorization=None,
        availability=None,
    )
    defaults.update(overrides)
    return CandidateProfile(**defaults)


def make_generator(handler) -> CoverLetterGenerator:
    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    analyzer = JobAnalyzer(client)
    return CoverLetterGenerator(client, analyzer)


def job_and_letter_handler(letter_payload: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        # job_analysis prompt template contains "Job description:", the
        # cover-letter draft prompt contains "Job title:" - distinguish on that.
        if "Job title:" in body["prompt"]:
            return httpx.Response(200, json={"response": json.dumps(letter_payload)})
        return httpx.Response(200, json={"response": json.dumps(JOB_EXTRACTION)})

    return handler


async def test_generate_successful_cover_letter():
    generator = make_generator(job_and_letter_handler(VALID_LETTER_DRAFT))
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    result = await generator.generate("We need a backend engineer skilled in Python.", context)

    assert result.requires_human_review is False
    assert result.cover_letter == VALID_LETTER_DRAFT["cover_letter"]
    assert result.word_count == len(VALID_LETTER_DRAFT["cover_letter"].split())
    assert "Backend Engineer" in result.cover_letter_markdown
    assert "Acme" in result.cover_letter_markdown
    assert result.factual_sources == ["Skill: Python"]


async def test_prompt_includes_actual_candidate_facts_for_grounding():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "Job title:" in body["prompt"]:
            captured["letter_prompt"] = body["prompt"]
            return httpx.Response(200, json={"response": json.dumps(VALID_LETTER_DRAFT)})
        return httpx.Response(200, json={"response": json.dumps(JOB_EXTRACTION)})

    generator = make_generator(handler)
    context = CandidateContext(
        profile=make_profile(first_name="Ada", last_name="Lovelace"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    await generator.generate("We need a backend engineer.", context)

    assert "Ada Lovelace" in captured["letter_prompt"]
    assert "Python" in captured["letter_prompt"]


async def test_missing_profile_information_requires_human_review_without_any_ollama_call():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called with an empty candidate context")

    generator = make_generator(handler)
    context = CandidateContext(profile=make_profile())  # entirely empty

    result = await generator.generate("We need a backend engineer.", context)

    assert result.requires_human_review is True
    assert result.cover_letter == ""
    assert result.reason


async def test_llm_reports_insufficient_information():
    generator = make_generator(job_and_letter_handler(INSUFFICIENT_LETTER_DRAFT))
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    result = await generator.generate("We need a backend engineer.", context)

    assert result.requires_human_review is True
    assert result.cover_letter == ""
    assert "education or experience" in result.reason


async def test_style_and_length_reflected_in_prompt():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "Job title:" in body["prompt"]:
            captured["prompt"] = body["prompt"]
            return httpx.Response(200, json={"response": json.dumps(VALID_LETTER_DRAFT)})
        return httpx.Response(200, json={"response": json.dumps(JOB_EXTRACTION)})

    generator = make_generator(handler)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    await generator.generate(
        "We need a backend engineer.",
        context,
        style=CoverLetterStyle.TECHNICAL,
        length=CoverLetterLength.SHORT,
    )

    assert "technical" in captured["prompt"].lower()
    assert "150 words" in captured["prompt"]


async def test_malformed_ollama_output_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "Job title:" in body["prompt"]:
            return httpx.Response(200, json={"response": json.dumps({"cover_letter": "x"})})
        return httpx.Response(200, json={"response": json.dumps(JOB_EXTRACTION)})

    generator = make_generator(handler)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    with pytest.raises(AIOutputValidationError):
        await generator.generate("We need a backend engineer.", context)


async def test_ollama_unavailable_propagates():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    generator = make_generator(handler)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None)],
    )

    with pytest.raises(OllamaUnavailableError):
        await generator.generate("We need a backend engineer.", context)
