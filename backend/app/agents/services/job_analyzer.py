"""Turns a raw job description into a validated JobAnalysis.

Pipeline: job description -> prompt -> Ollama (constrained to the
JobAnalysisExtraction JSON schema) -> parsed JSON -> Pydantic validation
-> JobAnalysis (extraction fields + the verbatim input as raw_description).

Never calls Ollama directly from a route handler - this is the only place
that does, aside from ResumeMatcher.
"""
import logging

from pydantic import ValidationError

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError
from app.agents.prompts import render_prompt
from app.agents.schemas.job_analysis import JobAnalysis, JobAnalysisExtraction

logger = logging.getLogger(__name__)


class JobAnalyzer:
    def __init__(self, ollama_client: OllamaClient):
        self._client = ollama_client

    async def analyze(self, job_description: str) -> JobAnalysis:
        if not job_description or not job_description.strip():
            raise ValueError("job_description must not be empty")

        prompt = render_prompt("job_analysis", job_description=job_description)
        raw = await self._client.generate_structured(
            prompt=prompt,
            schema=JobAnalysisExtraction.model_json_schema(),
        )

        try:
            extraction = JobAnalysisExtraction.model_validate(raw)
        except ValidationError as exc:
            logger.warning("Job analysis output failed schema validation")
            raise AIOutputValidationError(
                f"Ollama's job analysis output did not match the expected schema: {exc}"
            ) from exc

        return JobAnalysis(
            **extraction.model_dump(), raw_description=job_description
        )
