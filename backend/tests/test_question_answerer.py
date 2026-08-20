import json
import uuid

import httpx
import pytest

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError, OllamaUnavailableError
from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.agents.schemas.question_answer import (
    AnswerLength,
    AnswerSource,
    QuestionCategory,
)
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.models.candidate_profile import CandidateProfile
from app.models.skill import Skill
from app.schemas.answer_bank import AnswerBankCreate
from app.services import answer_bank_service

VALID_DRAFT = {
    "answer": "I am excited about this role because it combines backend engineering with AI.",
    "confidence": 0.9,
    "has_sufficient_information": True,
    "reason": None,
}

INSUFFICIENT_DRAFT = {
    "answer": "",
    "confidence": 0.2,
    "has_sufficient_information": False,
    "reason": "No project experience is on file to describe.",
}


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


def make_answerer(handler) -> QuestionAnswerer:
    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    analyzer = JobAnalyzer(client)
    return QuestionAnswerer(OllamaAnswerProvider(client), analyzer)


def refusing_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError("Ollama should not be called for this question")


async def test_deterministic_profile_answer_never_calls_ollama(db_session):
    answerer = make_answerer(refusing_handler)
    profile = make_profile(email="ada@example.com")
    context = CandidateContext(profile=profile)

    result = await answerer.answer(db_session, "What is your email?", context)

    assert result.answer == "ada@example.com"
    assert result.normalized_question == "what is your email"
    assert result.source == AnswerSource.PROFILE
    assert result.confidence == 1.0
    assert result.requires_human_review is False


async def test_skills_answer_from_resume_knowledge_base_never_calls_ollama(db_session):
    answerer = make_answerer(refusing_handler)
    profile = make_profile()
    context = CandidateContext(
        profile=profile, skills=[Skill(id=uuid.uuid4(), name="Python", category=None)]
    )

    result = await answerer.answer(db_session, "What programming languages do you know?", context)

    assert result.answer == "Python"
    assert result.source == AnswerSource.SKILLS


async def test_answer_bank_hit_never_calls_ollama(db_session):
    await answer_bank_service.create_answer(
        db_session,
        AnswerBankCreate(
            question="Why should we hire you?", answer="Because of my skills.", category=None, tags=[]
        ),
    )
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile())

    result = await answerer.answer(db_session, "Why should we hire you?", context)

    assert result.answer == "Because of my skills."
    assert result.source == AnswerSource.ANSWER_BANK
    assert result.requires_human_review is False


async def test_sensitive_question_requires_human_review_without_ollama_call(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile())

    result = await answerer.answer(db_session, "What is your gender?", context)

    assert result.requires_human_review is True
    assert result.source == AnswerSource.HUMAN_REQUIRED
    assert result.category == QuestionCategory.SENSITIVE
    assert result.answer is None


async def test_salary_question_requires_human_review_without_ollama_call(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile())

    result = await answerer.answer(db_session, "What is your expected salary?", context)

    assert result.requires_human_review is True
    assert result.category == QuestionCategory.SALARY


async def test_work_authorization_missing_requires_human_review(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile(work_authorization=None))

    result = await answerer.answer(
        db_session, "Are you authorized to work in this country?", context
    )

    assert result.requires_human_review is True
    assert result.source == AnswerSource.HUMAN_REQUIRED


async def test_work_authorization_present_is_answered_from_profile(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile(work_authorization="US Citizen"))

    result = await answerer.answer(
        db_session, "Are you authorized to work in this country?", context
    )

    assert result.answer == "US Citizen"
    assert result.requires_human_review is False


async def test_knockout_relocation_question_answered_deterministically(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile(relocation_preference="yes"))

    result = await answerer.answer(db_session, "Are you willing to relocate?", context)

    assert result.category == QuestionCategory.KNOCKOUT
    assert result.answer == "Yes"
    assert result.requires_human_review is False


async def test_knockout_backlog_question_never_calls_ollama_and_requires_review(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile())

    result = await answerer.answer(db_session, "Do you have any active backlogs?", context)

    assert result.category == QuestionCategory.KNOCKOUT
    assert result.answer == "Unknown"
    assert result.requires_human_review is True


async def test_no_candidate_data_requires_human_review_without_ollama_call(db_session):
    answerer = make_answerer(refusing_handler)
    context = CandidateContext(profile=make_profile())  # entirely empty

    result = await answerer.answer(db_session, "What is your greatest technical achievement?", context)

    assert result.requires_human_review is True
    assert result.source == AnswerSource.HUMAN_REQUIRED


async def test_contextual_answer_uses_llm_when_data_available(db_session):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(VALID_DRAFT)})

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    result = await answerer.answer(db_session, "Why do you want this job?", context)

    assert result.source == AnswerSource.LLM
    assert result.answer == VALID_DRAFT["answer"]
    assert result.requires_human_review is False


async def test_llm_reports_insufficient_information_requires_human_review(db_session):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(INSUFFICIENT_DRAFT)})

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    result = await answerer.answer(db_session, "Describe a challenging project you led.", context)

    assert result.requires_human_review is True
    assert result.category == QuestionCategory.HUMAN_REVIEW
    assert result.answer is None
    assert "project experience" in result.reason


async def test_low_confidence_llm_answer_still_flagged_for_review(db_session):
    low_confidence = {**VALID_DRAFT, "confidence": 0.3}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps(low_confidence)})

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    result = await answerer.answer(db_session, "Why do you want this job?", context)

    assert result.requires_human_review is True
    assert result.source == AnswerSource.LLM  # still an LLM answer, just flagged


async def test_ollama_output_failing_schema_validation_raises(db_session):
    # Syntactically valid JSON, but missing required fields (confidence,
    # has_sufficient_information) - must fail Pydantic validation, not be
    # silently accepted.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps({"answer": "Yes"})})

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    with pytest.raises(AIOutputValidationError):
        await answerer.answer(db_session, "Why do you want this job?", context)


async def test_ollama_unavailable_propagates(db_session):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    with pytest.raises(OllamaUnavailableError):
        await answerer.answer(db_session, "Why do you want this job?", context)


async def test_answer_length_is_reflected_in_prompt(db_session):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        captured["prompt"] = body["prompt"]
        return httpx.Response(200, json={"response": json.dumps(VALID_DRAFT)})

    answerer = make_answerer(handler)
    context = CandidateContext(profile=make_profile(first_name="Ada"))

    await answerer.answer(
        db_session, "Why do you want this job?", context, answer_length=AnswerLength.SHORT
    )

    assert "1-2 sentences" in captured["prompt"]
