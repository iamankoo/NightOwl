"""Abstraction QuestionAnswerer depends on for drafting a contextual
answer once every deterministic option (database, structured knowledge
base, Answer Bank, knockout evaluation) has been exhausted.

QuestionAnswerer only ever talks to this interface - never to OllamaClient
or a ChatGPT browser session directly - so a new provider can be added
later without changing QuestionAnswerer or FormFiller at all. See
ollama_provider.py and chatgpt_browser_provider.py for the two current
implementations.
"""
from abc import ABC, abstractmethod

from app.agents.schemas.question_answer import (
    AnswerLength,
    LLMAnswerDraft,
    QuestionCategory,
)


class ContextualAnswerProvider(ABC):
    @abstractmethod
    async def draft_answer(
        self,
        question: str,
        category: QuestionCategory,
        candidate_context: str,
        job_context: str,
        form_context: str | None,
        answer_length: AnswerLength,
    ) -> LLMAnswerDraft:
        """Returns a best-effort draft, self-reporting
        has_sufficient_information.

        Implementations must NEVER raise for an "expected" backend failure
        (authentication required, backend unavailable, response could not
        be reliably read/parsed) - they must convert those into a draft
        with has_sufficient_information=False and an explanatory `reason`
        instead. This keeps QuestionAnswerer's existing human-review
        routing (see question_answerer.answer()) the single place that
        decides what happens next, with zero special-casing per provider.
        """
