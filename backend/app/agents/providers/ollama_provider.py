"""The Ollama contextual-answer provider - kept available as an optional
fallback/development provider (AI_PROVIDER=ollama) even though it is no
longer the default (see chatgpt_browser_provider.py). This is exactly the
logic QuestionAnswerer used to contain inline before the provider
abstraction was introduced, relocated here unchanged.
"""
import logging

from pydantic import ValidationError

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError
from app.agents.prompts import render_prompt
from app.agents.providers.base import ContextualAnswerProvider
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


class OllamaAnswerProvider(ContextualAnswerProvider):
    def __init__(self, client: OllamaClient):
        self._client = client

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
            "question_answer",
            length_instruction=LENGTH_INSTRUCTIONS[answer_length],
            category=category.value,
            question=question,
            candidate_context=candidate_context,
            job_context=job_context,
            form_context_block=form_context_block,
        )
        raw = await self._client.generate_structured(
            prompt=prompt, schema=LLMAnswerDraft.model_json_schema()
        )
        try:
            return LLMAnswerDraft.model_validate(raw)
        except ValidationError as exc:
            logger.warning("Question-answer output failed schema validation")
            raise AIOutputValidationError(
                f"Ollama's answer output did not match the expected schema: {exc}"
            ) from exc
