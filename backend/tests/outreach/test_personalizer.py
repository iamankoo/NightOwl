"""OutreachPersonalizer tests (Phase 6D spec section 38). Mirrors
tests/test_chatgpt_provider.py's fake-provider pattern - no real ChatGPT
account or Ollama call involved anywhere here.
"""
import uuid

from app.agents.schemas.question_answer import LLMAnswerDraft, QuestionCategory
from app.agents.services.candidate_context import CandidateContext
from app.models.candidate_profile import CandidateProfile
from app.models.skill import Skill
from app.outreach.personalizer import OutreachPersonalizer


class FakeProvider:
    """A minimal ContextualAnswerProvider double - records every call and
    returns whatever the test configured."""

    def __init__(self, draft: LLMAnswerDraft):
        self._draft = draft
        self.calls: list[dict] = []

    async def draft_answer(self, question, category, candidate_context, job_context, form_context, answer_length):
        self.calls.append(
            dict(
                question=question,
                category=category,
                candidate_context=candidate_context,
                job_context=job_context,
                form_context=form_context,
                answer_length=answer_length,
            )
        )
        return self._draft


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(id=uuid.uuid4(), first_name="Ada", last_name="Lovelace", email="ada@example.com")
    defaults.update(overrides)
    return CandidateProfile(**defaults)


async def test_no_candidate_data_skips_the_provider_entirely():
    provider = FakeProvider(LLMAnswerDraft(answer="should never be used", confidence=0.9, has_sufficient_information=True))
    personalizer = OutreachPersonalizer(provider)
    context = CandidateContext(profile=make_profile(first_name=None, last_name=None, email=None))

    text, used = await personalizer.personalize_intro(context, "Acme", "Backend Engineer", "recruiter outreach")

    assert text == ""
    assert used is False
    assert provider.calls == []


async def test_grounded_successful_personalization_is_used():
    provider = FakeProvider(
        LLMAnswerDraft(answer="I built a REST API used by 500 daily users.", confidence=0.8, has_sufficient_information=True)
    )
    personalizer = OutreachPersonalizer(provider)
    context = CandidateContext(
        profile=make_profile(), skills=[Skill(id=uuid.uuid4(), name="Python", category=None)]
    )

    text, used = await personalizer.personalize_intro(context, "Acme", "Backend Engineer", "recruiter outreach")

    assert text == "I built a REST API used by 500 daily users."
    assert used is True
    assert len(provider.calls) == 1
    assert provider.calls[0]["category"] == QuestionCategory.OTHER


async def test_insufficient_information_never_fabricates_a_sentence():
    provider = FakeProvider(LLMAnswerDraft(answer="", confidence=0.0, has_sufficient_information=False, reason="not enough data"))
    personalizer = OutreachPersonalizer(provider)
    context = CandidateContext(profile=make_profile(), skills=[Skill(id=uuid.uuid4(), name="Python", category=None)])

    text, used = await personalizer.personalize_intro(context, "Acme", "Backend Engineer", "recruiter outreach")

    assert text == ""
    assert used is False


async def test_prompt_never_hardcodes_a_fabricated_fact_and_grounds_in_context():
    provider = FakeProvider(LLMAnswerDraft(answer="Grounded sentence.", confidence=0.8, has_sufficient_information=True))
    personalizer = OutreachPersonalizer(provider)
    context = CandidateContext(profile=make_profile(), skills=[Skill(id=uuid.uuid4(), name="Python", category=None)])

    await personalizer.personalize_intro(context, "Acme", "Backend Engineer", "recruiter outreach")

    question = provider.calls[0]["question"]
    # The instruction text must ground the model in the supplied
    # candidate_context, not assert any fact about the candidate itself.
    assert "do not invent" in question.lower()
    assert "Ada Lovelace" not in question
    assert "Python" in provider.calls[0]["candidate_context"]
