"""Unit/mocked tests for the ChatGPT browser provider (see
app/agents/providers/chatgpt_browser_provider.py). None of these require a
real ChatGPT account or a live browser: the provider is exercised against
a fake session object satisfying ChatGPTSessionLike (just an
`async def ask(self, prompt: str) -> str`), the same dependency-injection
pattern this project already uses for OllamaClient's httpx.MockTransport.
"""
import uuid

import httpx

from app.agents.clients.ollama_client import OllamaClient
from app.agents.providers.chatgpt_browser_provider import ChatGPTBrowserProvider
from app.agents.providers.exceptions import (
    ChatGPTAuthenticationRequiredError,
    ChatGPTExtractionError,
    ChatGPTUnavailableError,
)
from app.agents.schemas.question_answer import (
    AnswerLength,
    AnswerSource,
    QuestionCategory,
)
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.models.project import Project
from app.schemas.answer_bank import AnswerBankCreate
from app.services import answer_bank_service
from tests.test_question_answerer import make_profile


class FakeChatGPTSession:
    """Records every prompt it was asked and returns/raises whatever the
    test configured - stands in for a real ChatGPTBrowserSession, with no
    Playwright or live chatgpt.com involved."""

    def __init__(self, response: str | None = None, error: Exception | None = None):
        self._response = response
        self._error = error
        self.calls: list[str] = []

    async def ask(self, prompt: str) -> str:
        self.calls.append(prompt)
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response


def _refusing_job_analyzer() -> JobAnalyzer:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("JobAnalyzer/Ollama should not be called in these ChatGPT-provider tests")

    client = OllamaClient(base_url="http://fake-ollama", model="test-model", transport=httpx.MockTransport(refuse))
    return JobAnalyzer(client)


def make_chatgpt_answerer(session: FakeChatGPTSession) -> QuestionAnswerer:
    return QuestionAnswerer(ChatGPTBrowserProvider(session), _refusing_job_analyzer())


# --- Provider-level unit tests (scenario 20) --------------------------------


async def test_chatgpt_provider_returns_answer_from_session():
    session = FakeChatGPTSession(response="I am excited about this backend role.")
    provider = ChatGPTBrowserProvider(session)

    draft = await provider.draft_answer(
        question="Why do you want this job?",
        category=QuestionCategory.MOTIVATION,
        candidate_context="Name: Ada Lovelace",
        job_context="Job title: Backend Engineer",
        form_context=None,
        answer_length=AnswerLength.SHORT,
    )

    assert draft.has_sufficient_information is True
    assert draft.answer == "I am excited about this backend role."
    assert len(session.calls) == 1
    assert "Why do you want this job?" in session.calls[0]
    assert "Name: Ada Lovelace" in session.calls[0]


async def test_chatgpt_provider_insufficient_information_sentinel_routes_to_human_review():
    session = FakeChatGPTSession(response="INSUFFICIENT_INFORMATION")
    provider = ChatGPTBrowserProvider(session)

    draft = await provider.draft_answer(
        question="Describe your most significant project.",
        category=QuestionCategory.PROJECTS,
        candidate_context="No candidate information available.",
        job_context="No job description was provided.",
        form_context=None,
        answer_length=AnswerLength.MEDIUM,
    )

    assert draft.has_sufficient_information is False
    assert draft.answer == ""


async def test_chatgpt_provider_authentication_required_returns_human_review_draft():
    session = FakeChatGPTSession(error=ChatGPTAuthenticationRequiredError("not signed in"))
    provider = ChatGPTBrowserProvider(session)

    draft = await provider.draft_answer(
        question="Why should we hire you?",
        category=QuestionCategory.MOTIVATION,
        candidate_context="Name: Ada",
        job_context="No job description was provided.",
        form_context=None,
        answer_length=AnswerLength.SHORT,
    )

    assert draft.has_sufficient_information is False
    assert draft.reason is not None and draft.reason.startswith("CHATGPT_AUTHENTICATION_REQUIRED")


async def test_chatgpt_provider_unavailable_returns_human_review_draft():
    session = FakeChatGPTSession(error=ChatGPTUnavailableError("timed out"))
    provider = ChatGPTBrowserProvider(session)

    draft = await provider.draft_answer(
        question="Why should we hire you?",
        category=QuestionCategory.MOTIVATION,
        candidate_context="Name: Ada",
        job_context="No job description was provided.",
        form_context=None,
        answer_length=AnswerLength.SHORT,
    )

    assert draft.has_sufficient_information is False
    assert draft.reason is not None and draft.reason.startswith("CHATGPT_UNAVAILABLE")


async def test_chatgpt_provider_extraction_failure_returns_human_review_draft():
    session = FakeChatGPTSession(error=ChatGPTExtractionError("could not find response element"))
    provider = ChatGPTBrowserProvider(session)

    draft = await provider.draft_answer(
        question="Why should we hire you?",
        category=QuestionCategory.MOTIVATION,
        candidate_context="Name: Ada",
        job_context="No job description was provided.",
        form_context=None,
        answer_length=AnswerLength.SHORT,
    )

    assert draft.has_sufficient_information is False
    assert draft.reason is not None and draft.reason.startswith("CHATGPT_EXTRACTION_FAILED")


# --- End-to-end through QuestionAnswerer (scenarios 21-24) ------------------


async def test_deterministic_profile_answer_does_not_open_chatgpt(db_session):
    session = FakeChatGPTSession(response="should never be used")
    answerer = make_chatgpt_answerer(session)
    profile = make_profile(email="ada@example.com")
    context = CandidateContext(profile=profile)

    result = await answerer.answer(db_session, "What is your email?", context)

    assert result.answer == "ada@example.com"
    assert result.source == AnswerSource.PROFILE
    assert session.calls == []


async def test_answer_bank_hit_does_not_open_chatgpt(db_session):
    await answer_bank_service.create_answer(
        db_session,
        AnswerBankCreate(
            question="Why should we hire you?", answer="Because of my skills.", category=None, tags=[]
        ),
    )
    session = FakeChatGPTSession(response="should never be used")
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(profile=make_profile())

    result = await answerer.answer(db_session, "Why should we hire you?", context)

    assert result.answer == "Because of my skills."
    assert result.source == AnswerSource.ANSWER_BANK
    assert session.calls == []


async def test_knockout_question_does_not_open_chatgpt(db_session):
    session = FakeChatGPTSession(response="should never be used")
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(profile=make_profile(relocation_preference="yes"))

    result = await answerer.answer(db_session, "Are you willing to relocate?", context)

    assert result.category == QuestionCategory.KNOCKOUT
    assert session.calls == []


async def test_unresolved_contextual_question_invokes_chatgpt_provider(db_session):
    session = FakeChatGPTSession(response="I led a small team building a REST API in Python.")
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        projects=[
            Project(
                id=uuid.uuid4(),
                name="TeamAPI",
                description="A REST API built with a small team.",
                technologies=["Python"],
            )
        ],
    )

    result = await answerer.answer(db_session, "Describe your most significant project.", context)

    assert len(session.calls) == 1
    assert result.answer == "I led a small team building a REST API in Python."
    assert result.source == AnswerSource.LLM
    assert result.requires_human_review is False


async def test_chatgpt_authentication_required_surfaces_as_human_review(db_session):
    session = FakeChatGPTSession(error=ChatGPTAuthenticationRequiredError("not signed in"))
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        projects=[Project(id=uuid.uuid4(), name="X", description="Y", technologies=[])],
    )

    result = await answerer.answer(db_session, "Describe your most significant project.", context)

    assert result.requires_human_review is True
    assert "CHATGPT_AUTHENTICATION_REQUIRED" in (result.reason or "")


async def test_chatgpt_extraction_failure_surfaces_as_human_review(db_session):
    session = FakeChatGPTSession(error=ChatGPTExtractionError("unreadable UI"))
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        projects=[Project(id=uuid.uuid4(), name="X", description="Y", technologies=[])],
    )

    result = await answerer.answer(db_session, "Describe your most significant project.", context)

    assert result.requires_human_review is True
    assert "CHATGPT_EXTRACTION_FAILED" in (result.reason or "")


async def test_chatgpt_unavailable_surfaces_as_human_review(db_session):
    session = FakeChatGPTSession(error=ChatGPTUnavailableError("could not reach chatgpt.com"))
    answerer = make_chatgpt_answerer(session)
    context = CandidateContext(
        profile=make_profile(first_name="Ada"),
        projects=[Project(id=uuid.uuid4(), name="X", description="Y", technologies=[])],
    )

    result = await answerer.answer(db_session, "Describe your most significant project.", context)

    assert result.requires_human_review is True
    assert "CHATGPT_UNAVAILABLE" in (result.reason or "")
