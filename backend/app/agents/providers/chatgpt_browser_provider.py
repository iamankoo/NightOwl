"""ChatGPT-via-dedicated-browser contextual-answer provider - the default
provider (AI_PROVIDER=chatgpt_browser). Drives NightOwl's own persistent
ChatGPT browser session (see chatgpt_session.py) instead of calling the
OpenAI API - no API key is used or required.

Grounds every prompt in the same CandidateContext/job-context text
QuestionAnswerer already builds (never the raw database, never more
sensitive information than that context already omits - see
CandidateContext.as_prompt_text(), which never includes gender,
nationality, or date of birth). Never raises for an expected failure mode
(not signed in, unreachable, unreadable response) - always converts those
into a human-review draft instead, per the ContextualAnswerProvider
contract.
"""
import logging
from typing import Protocol

from app.agents.prompts import render_prompt
from app.agents.providers.base import ContextualAnswerProvider
from app.agents.providers.exceptions import (
    ChatGPTAuthenticationRequiredError,
    ChatGPTExtractionError,
    ChatGPTProviderError,
    ChatGPTUnavailableError,
)
from app.agents.schemas.question_answer import (
    AnswerLength,
    LLMAnswerDraft,
    QuestionCategory,
)

logger = logging.getLogger(__name__)

LENGTH_INSTRUCTIONS: dict[AnswerLength, str] = {
    AnswerLength.SHORT: "1-2 sentences",
    AnswerLength.MEDIUM: "2-4 sentences",
    AnswerLength.LONG: "1-2 short paragraphs",
}

_INSUFFICIENT_SENTINEL = "INSUFFICIENT_INFORMATION"

# A fixed, moderate default: ChatGPT's chat UI has no numeric
# self-reported confidence the way Ollama's structured output does. Below
# QuestionAnswerer's CONFIDENCE_REVIEW_THRESHOLD (0.5) would force every
# successful answer to human review regardless of quality, which isn't
# the intent - the INSUFFICIENT_INFORMATION sentinel is what routes to
# human review, not a manufactured low confidence score.
_DEFAULT_CONFIDENCE = 0.75


class ChatGPTSessionLike(Protocol):
    """The only thing this provider needs from a ChatGPT session - lets
    tests inject a fake/mock session instead of a real Playwright-backed
    ChatGPTBrowserSession, with no live ChatGPT account required."""

    async def ask(self, prompt: str) -> str: ...


class ChatGPTBrowserProvider(ContextualAnswerProvider):
    def __init__(self, session: ChatGPTSessionLike):
        self._session = session

    async def draft_answer(
        self,
        question: str,
        category: QuestionCategory,
        candidate_context: str,
        job_context: str,
        form_context: str | None,
        answer_length: AnswerLength,
    ) -> LLMAnswerDraft:
        form_context_block = (
            f'\nSurrounding form context:\n"""\n{form_context}\n"""\n'
            if form_context and form_context.strip()
            else ""
        )
        prompt = render_prompt(
            "chatgpt_answer",
            length_instruction=LENGTH_INSTRUCTIONS[answer_length],
            question=question,
            candidate_context=candidate_context,
            job_context=job_context,
            form_context_block=form_context_block,
        )

        try:
            raw_text = await self._session.ask(prompt)
        except ChatGPTAuthenticationRequiredError as exc:
            logger.info("chatgpt_provider.authentication_required")
            return LLMAnswerDraft(
                answer="",
                confidence=0.0,
                has_sufficient_information=False,
                reason=f"CHATGPT_AUTHENTICATION_REQUIRED: {exc}",
            )
        except ChatGPTUnavailableError as exc:
            logger.warning("chatgpt_provider.unavailable")
            return LLMAnswerDraft(
                answer="",
                confidence=0.0,
                has_sufficient_information=False,
                reason=f"CHATGPT_UNAVAILABLE: {exc}",
            )
        except ChatGPTExtractionError as exc:
            logger.warning("chatgpt_provider.extraction_failed")
            return LLMAnswerDraft(
                answer="",
                confidence=0.0,
                has_sufficient_information=False,
                reason=f"CHATGPT_EXTRACTION_FAILED: {exc}",
            )
        except ChatGPTProviderError as exc:  # pragma: no cover - defensive catch-all
            logger.warning("chatgpt_provider.error")
            return LLMAnswerDraft(
                answer="",
                confidence=0.0,
                has_sufficient_information=False,
                reason=f"CHATGPT_UNAVAILABLE: {exc}",
            )

        cleaned = raw_text.strip()
        if not cleaned or _INSUFFICIENT_SENTINEL in cleaned.upper():
            return LLMAnswerDraft(
                answer="",
                confidence=0.0,
                has_sufficient_information=False,
                reason="ChatGPT indicated insufficient candidate information to answer this question.",
            )

        return LLMAnswerDraft(
            answer=cleaned, confidence=_DEFAULT_CONFIDENCE, has_sufficient_information=True, reason=None
        )
