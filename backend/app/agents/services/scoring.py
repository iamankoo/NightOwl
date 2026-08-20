"""Deterministic, documented resume-match scoring.

The overall score is a weighted sum of five components, each on a 0-1
scale before weighting:

    required_skills_score   fraction of the job's required_skills found
                             in the resume text (1.0 if the job listed
                             none - an unlisted requirement can't be
                             unmet)
    preferred_skills_score  same, for preferred_skills
    experience_score        LLM-judged fit of apparent experience vs.
                             the stated experience level (0-1, grounded
                             in the resume text - see ResumeAssessment)
    education_score         LLM-judged fit of apparent education vs.
                             stated education requirements (0-1)
    role_relevance_score    LLM-judged overall relevance of the resume
                             to this specific role (0-1)

    overall = 100 * sum(component * weight for each component)

Weights are configurable (Settings.weight_*) and default to:
required=0.40, preferred=0.15, experience=0.20, education=0.10,
role_relevance=0.15 (sums to 1.0). If the configured weights don't sum to
1.0 (e.g. misconfigured .env), they're normalized here defensively so the
score always stays on a 0-100 scale.

Given the same five component scores and the same weights, this function
always returns the same overall score - it does no I/O and calls no LLM.
The only place non-determinism can enter the pipeline is upstream, in how
experience_score/education_score/role_relevance_score were produced.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ScoringWeights:
    required_skills: float
    preferred_skills: float
    experience: float
    education: float
    role_relevance: float

    def normalized(self) -> "ScoringWeights":
        total = (
            self.required_skills
            + self.preferred_skills
            + self.experience
            + self.education
            + self.role_relevance
        )
        if total <= 0:
            raise ValueError("Scoring weights must sum to a positive number")
        return ScoringWeights(
            required_skills=self.required_skills / total,
            preferred_skills=self.preferred_skills / total,
            experience=self.experience / total,
            education=self.education / total,
            role_relevance=self.role_relevance / total,
        )

    def as_dict(self) -> dict[str, float]:
        return {
            "required_skills": self.required_skills,
            "preferred_skills": self.preferred_skills,
            "experience": self.experience,
            "education": self.education,
            "role_relevance": self.role_relevance,
        }


def skill_coverage(matched: list[str], total: list[str]) -> float:
    """Fraction of `total` present in `matched`. A job that lists no
    requirement in this category is treated as fully satisfied (1.0),
    not as a penalty against every resume."""
    if not total:
        return 1.0
    return len(matched) / len(total)


def compute_overall_score(
    required_skills_score: float,
    preferred_skills_score: float,
    experience_score: float,
    education_score: float,
    role_relevance_score: float,
    weights: ScoringWeights,
) -> float:
    w = weights.normalized()
    raw = (
        required_skills_score * w.required_skills
        + preferred_skills_score * w.preferred_skills
        + experience_score * w.experience
        + education_score * w.education
        + role_relevance_score * w.role_relevance
    )
    return round(raw * 100, 2)


def label_match(score: float) -> str:
    """Deterministic categorical label for a 0-1 component score, used
    for the human-readable experience_match/education_match fields."""
    if score >= 0.75:
        return "Meets requirement"
    if score >= 0.4:
        return "Partially meets requirement"
    return "Does not meet requirement"


# Resume-selection safety thresholds (ResumeMatchResult.overall_score is
# 0-100). Kept here - not in app/jobs/processor.py or
# app/agents/services/job_matching_service.py - specifically so both of
# those modules can import them without creating a circular import
# between the two (job_matching_service reuses JobProcessor's exact
# thresholds; processor.py is the module that originally defined this
# safety behavior in Phase 6A). Never a second/drifting definition of
# "confident enough" or "too close to call" - every caller imports from
# here.
MIN_CONFIDENT_MATCH_SCORE = 35.0
MIN_MATCH_MARGIN = 3.0
