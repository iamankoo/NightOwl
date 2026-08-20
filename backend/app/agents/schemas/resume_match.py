"""Structured resume-matching output.

ResumeAssessment is the only part of a match that comes from the LLM: a
qualitative, bounded (0-1) judgment of experience/education/role fit plus
a short explanation, grounded only in the supplied resume text. Skill
matching is deliberately NOT done by the LLM - see
app.agents.services.resume_matcher.match_skills - it's plain keyword
matching against the resume text, so it's fully deterministic and
auditable. The overall_score is then computed from these pieces by a
documented weighted formula (see ScoringWeights), never asked of the LLM
directly - see "Do not allow the LLM to return an arbitrary score with no
basis" in the Phase 3 spec.
"""
import uuid

from pydantic import BaseModel, Field


class ResumeAssessment(BaseModel):
    """What we ask Ollama to produce for a single job/resume pair."""

    experience_match_score: float = Field(ge=0, le=1)
    education_match_score: float = Field(ge=0, le=1)
    role_relevance_score: float = Field(ge=0, le=1)
    reasoning: str


class ScoreBreakdown(BaseModel):
    """Every component that fed into overall_score, and the weight it was
    given - so the score is auditable rather than a black-box number."""

    required_skills_score: float
    preferred_skills_score: float
    experience_score: float
    education_score: float
    role_relevance_score: float
    weights: dict[str, float]


class ResumeMatchResult(BaseModel):
    resume_id: uuid.UUID
    resume_name: str
    overall_score: float = Field(ge=0, le=100)
    matched_required_skills: list[str]
    missing_required_skills: list[str]
    matched_preferred_skills: list[str]
    missing_preferred_skills: list[str]
    experience_match: str
    education_match: str
    reasoning: str
    score_breakdown: ScoreBreakdown


class MatchResumesResult(BaseModel):
    results: list[ResumeMatchResult]
    recommended_resume_id: uuid.UUID | None = None
    message: str | None = None
