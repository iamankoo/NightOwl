"""Matches a JobAnalysis against every resume in the library.

Required/preferred skill matching is plain deterministic keyword matching
against resume text (see match_skills) - no LLM involved, fully auditable.
The LLM is used only for the three qualitative, bounded (0-1) judgments in
ResumeAssessment (experience/education/role fit), grounded in the resume
text and validated by Pydantic. The final overall_score is then computed
by scoring.compute_overall_score, a pure deterministic function - the LLM
never gets to hand back an arbitrary final number.

Resumes whose extraction failed (no extracted_text) are still returned in
the results, clearly flagged, but no LLM call is made for them and every
score is 0 - there's nothing to match against.
"""
import logging
import re

from pydantic import ValidationError

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import AIOutputValidationError
from app.agents.prompts import render_prompt
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.resume_match import (
    MatchResumesResult,
    ResumeAssessment,
    ResumeMatchResult,
    ScoreBreakdown,
)
from app.agents.services.scoring import (
    ScoringWeights,
    compute_overall_score,
    label_match,
    skill_coverage,
)
from app.models.resume import Resume

logger = logging.getLogger(__name__)

NO_TEXT_REASONING = (
    "This resume has no extracted text available (extraction failed or is "
    "still pending), so it cannot be matched against the job description."
)


def match_skills(skills: list[str], resume_text: str) -> tuple[list[str], list[str]]:
    """Case-insensitive, word-boundary keyword match of each skill against
    resume_text. Deterministic and auditable - the same skill list and
    resume text always produce the same matched/missing split."""
    text_lower = resume_text.lower()
    matched, missing = [], []
    for skill in skills:
        pattern = r"\b" + re.escape(skill.lower()) + r"\b"
        if re.search(pattern, text_lower):
            matched.append(skill)
        else:
            missing.append(skill)
    return matched, missing


class ResumeMatcher:
    def __init__(self, ollama_client: OllamaClient, weights: ScoringWeights):
        self._client = ollama_client
        self._weights = weights

    async def _assess(self, job_analysis: JobAnalysis, resume_text: str) -> ResumeAssessment:
        prompt = render_prompt(
            "resume_matching",
            job_title=job_analysis.job_title or "Not specified",
            experience_level=job_analysis.experience_level or "Not specified",
            required_skills=", ".join(job_analysis.required_skills) or "None listed",
            education_requirements=", ".join(job_analysis.education_requirements)
            or "None listed",
            resume_text=resume_text,
        )
        raw = await self._client.generate_structured(
            prompt=prompt, schema=ResumeAssessment.model_json_schema()
        )
        try:
            return ResumeAssessment.model_validate(raw)
        except ValidationError as exc:
            logger.warning("Resume assessment output failed schema validation")
            raise AIOutputValidationError(
                f"Ollama's resume assessment output did not match the expected schema: {exc}"
            ) from exc

    async def match_resume(
        self, job_analysis: JobAnalysis, resume: Resume
    ) -> ResumeMatchResult:
        resume_text = resume.extracted_text

        if not resume_text or not resume_text.strip():
            zero_breakdown = ScoreBreakdown(
                required_skills_score=0.0,
                preferred_skills_score=0.0,
                experience_score=0.0,
                education_score=0.0,
                role_relevance_score=0.0,
                weights=self._weights.normalized().as_dict(),
            )
            return ResumeMatchResult(
                resume_id=resume.id,
                resume_name=resume.display_name,
                overall_score=0.0,
                matched_required_skills=[],
                missing_required_skills=list(job_analysis.required_skills),
                matched_preferred_skills=[],
                missing_preferred_skills=list(job_analysis.preferred_skills),
                experience_match="Unknown - no resume text",
                education_match="Unknown - no resume text",
                reasoning=NO_TEXT_REASONING,
                score_breakdown=zero_breakdown,
            )

        matched_required, missing_required = match_skills(
            job_analysis.required_skills, resume_text
        )
        matched_preferred, missing_preferred = match_skills(
            job_analysis.preferred_skills, resume_text
        )
        required_score = skill_coverage(matched_required, job_analysis.required_skills)
        preferred_score = skill_coverage(
            matched_preferred, job_analysis.preferred_skills
        )

        assessment = await self._assess(job_analysis, resume_text)

        overall = compute_overall_score(
            required_skills_score=required_score,
            preferred_skills_score=preferred_score,
            experience_score=assessment.experience_match_score,
            education_score=assessment.education_match_score,
            role_relevance_score=assessment.role_relevance_score,
            weights=self._weights,
        )

        breakdown = ScoreBreakdown(
            required_skills_score=required_score,
            preferred_skills_score=preferred_score,
            experience_score=assessment.experience_match_score,
            education_score=assessment.education_match_score,
            role_relevance_score=assessment.role_relevance_score,
            weights=self._weights.normalized().as_dict(),
        )

        return ResumeMatchResult(
            resume_id=resume.id,
            resume_name=resume.display_name,
            overall_score=overall,
            matched_required_skills=matched_required,
            missing_required_skills=missing_required,
            matched_preferred_skills=matched_preferred,
            missing_preferred_skills=missing_preferred,
            experience_match=label_match(assessment.experience_match_score),
            education_match=label_match(assessment.education_match_score),
            reasoning=assessment.reasoning,
            score_breakdown=breakdown,
        )

    async def match_all(
        self, job_analysis: JobAnalysis, resumes: list[Resume]
    ) -> MatchResumesResult:
        if not resumes:
            return MatchResumesResult(
                results=[],
                recommended_resume_id=None,
                message="No resumes available to match against. Upload a resume first.",
            )

        results = [await self.match_resume(job_analysis, r) for r in resumes]
        results.sort(key=lambda r: r.overall_score, reverse=True)
        recommended_id = results[0].resume_id if results[0].overall_score > 0 else None

        return MatchResumesResult(results=results, recommended_resume_id=recommended_id)
