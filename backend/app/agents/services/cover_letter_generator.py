"""Generates a cover letter grounded only in the candidate's structured
knowledge base + resume excerpt + job analysis. Mirrors QuestionAnswerer's
factual-safety mechanism: the model self-reports has_sufficient_information,
and a candidate with too little on file gets requires_human_review instead
of a fabricated, generic-sounding letter.
"""
import logging

from pydantic import ValidationError

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError
from app.agents.prompts import render_prompt
from app.agents.schemas.cover_letter import (
    CoverLetter,
    CoverLetterLength,
    CoverLetterStyle,
    LLMCoverLetterDraft,
)
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import job_context_text

logger = logging.getLogger(__name__)

LENGTH_WORDS: dict[CoverLetterLength, int] = {
    CoverLetterLength.SHORT: 150,
    CoverLetterLength.STANDARD: 250,
    CoverLetterLength.LONG: 400,
}

STYLE_INSTRUCTIONS: dict[CoverLetterStyle, str] = {
    CoverLetterStyle.PROFESSIONAL: "formal and professional",
    CoverLetterStyle.CONCISE: "concise, no filler, straight to the point",
    CoverLetterStyle.ENTHUSIASTIC: "warm and enthusiastic, while staying strictly factual",
    CoverLetterStyle.TECHNICAL: "technical, emphasizing specific tools and technical depth",
}


class CoverLetterGenerator:
    def __init__(self, ollama_client: OllamaClient, job_analyzer: JobAnalyzer):
        self._client = ollama_client
        self._job_analyzer = job_analyzer

    async def generate(
        self,
        job_description: str,
        context: CandidateContext,
        style: CoverLetterStyle = CoverLetterStyle.PROFESSIONAL,
        length: CoverLetterLength = CoverLetterLength.STANDARD,
    ) -> CoverLetter:
        # Checked before analyzing the job description - no point spending
        # an Ollama call on job analysis if there's nothing to write about.
        if not context.has_any_data():
            return CoverLetter(
                cover_letter="",
                cover_letter_markdown="",
                word_count=0,
                key_points_used=[],
                factual_sources=[],
                requires_human_review=True,
                reason="No candidate information available yet to draft a factual cover letter.",
            )

        job_analysis = await self._job_analyzer.analyze(job_description)
        draft = await self._draft(job_analysis, context, style, length)

        if not draft.has_sufficient_information:
            return CoverLetter(
                cover_letter="",
                cover_letter_markdown="",
                word_count=0,
                key_points_used=draft.key_points_used,
                factual_sources=draft.factual_sources,
                requires_human_review=True,
                reason=draft.reason
                or "Insufficient candidate information to draft a factual cover letter.",
            )

        word_count = len(draft.cover_letter.split())
        return CoverLetter(
            cover_letter=draft.cover_letter,
            cover_letter_markdown=_to_markdown(job_analysis, draft.cover_letter),
            word_count=word_count,
            key_points_used=draft.key_points_used,
            factual_sources=draft.factual_sources,
            requires_human_review=False,
        )

    async def _draft(
        self,
        job_analysis: JobAnalysis,
        context: CandidateContext,
        style: CoverLetterStyle,
        length: CoverLetterLength,
    ) -> LLMCoverLetterDraft:
        prompt = render_prompt(
            "cover_letter",
            style_instruction=STYLE_INSTRUCTIONS[style],
            length_words=str(LENGTH_WORDS[length]),
            job_title=job_analysis.job_title or "Not specified",
            company=job_analysis.company or "Not specified",
            job_context=job_context_text(job_analysis),
            candidate_context=context.as_prompt_text(),
        )
        raw = await self._client.generate_structured(
            prompt=prompt, schema=LLMCoverLetterDraft.model_json_schema()
        )
        try:
            return LLMCoverLetterDraft.model_validate(raw)
        except ValidationError as exc:
            logger.warning("Cover letter output failed schema validation")
            raise AIOutputValidationError(
                f"Ollama's cover letter output did not match the expected schema: {exc}"
            ) from exc


def _to_markdown(job_analysis: JobAnalysis, text: str) -> str:
    title = job_analysis.job_title or "the position"
    heading = f"# Cover Letter — {title}"
    if job_analysis.company:
        heading += f" at {job_analysis.company}"
    return f"{heading}\n\n{text}"
