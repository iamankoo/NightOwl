"""Structured job/candidate matching output - Phase 7C.

JobMatchResult is a pure, explainable RECOMMENDATION: how well a specific
job (already extracted/analyzed via the existing JobAnalysis pipeline)
matches the candidate's Knowledge Base (via CandidateContextService,
Phase 7B) and resume library (via the existing ResumeMatcher, unchanged).
Nothing in this schema - or the service that produces it - queues,
applies, or contacts anyone; see JobMatchingService's module docstring.

MatchStatus.UNKNOWN is a first-class value everywhere it appears - never
silently treated as a mismatch anywhere downstream (scoring, knockouts,
or the frontend). See "UNKNOWN never becomes FAIL" throughout this
module and JobMatchingService.
"""
import enum
import uuid

from pydantic import BaseModel


class MatchStatus(str, enum.Enum):
    MATCH = "match"
    PARTIAL = "partial"
    MISMATCH = "mismatch"
    UNKNOWN = "unknown"
    # The job stated no requirement at all in this dimension - distinct
    # from UNKNOWN (which means "a requirement exists but we can't verify
    # it"); mirrors scoring.skill_coverage's existing "no requirement ==
    # fully satisfied" precedent.
    NOT_APPLICABLE = "not_applicable"


class KnockoutStatus(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class Recommendation(str, enum.Enum):
    STRONG_MATCH = "strong_match"
    GOOD_MATCH = "good_match"
    WEAK_MATCH = "weak_match"
    NOT_RECOMMENDED = "not_recommended"
    HUMAN_REVIEW = "human_review"


class KnockoutCheck(BaseModel):
    requirement: str
    status: KnockoutStatus
    reason: str


class RoleMatch(BaseModel):
    status: MatchStatus
    matched_roles: list[str]
    best_priority_rank: int | None
    reason: str


class SkillMatch(BaseModel):
    status: MatchStatus
    required_coverage: float
    preferred_coverage: float
    matched_required: list[str]
    missing_required: list[str]
    matched_preferred: list[str]
    missing_preferred: list[str]
    unknown_skills: list[str]
    reason: str


class ExperienceMatch(BaseModel):
    status: MatchStatus
    reason: str


class EducationMatch(BaseModel):
    status: MatchStatus
    cgpa_requirement_met: bool | None
    reason: str


class EmploymentTypeMatch(BaseModel):
    status: MatchStatus
    reason: str


class WorkModeMatch(BaseModel):
    status: MatchStatus
    detected_work_mode: str | None
    reason: str


class LocationMatch(BaseModel):
    status: MatchStatus
    reason: str


class AvailabilityMatch(BaseModel):
    status: MatchStatus
    requested_start_date: str | None
    candidate_available_from: str | None
    human_review_required: bool
    reason: str


class SalaryMatch(BaseModel):
    status: MatchStatus
    job_salary_lpa_min: float | None
    job_salary_lpa_max: float | None
    candidate_expected_lpa: float | None
    reason: str


class ResumeMatchSummary(BaseModel):
    recommended_resume_id: uuid.UUID | None
    recommended_resume_name: str | None
    overall_score: float | None
    ambiguous: bool
    reason: str


class JobMatchResult(BaseModel):
    job_id: uuid.UUID | None
    overall_score: float
    recommendation: Recommendation
    confidence: float

    role_match: RoleMatch
    skill_match: SkillMatch
    experience_match: ExperienceMatch
    education_match: EducationMatch
    employment_type_match: EmploymentTypeMatch
    work_mode_match: WorkModeMatch
    location_match: LocationMatch
    availability_match: AvailabilityMatch
    salary_match: SalaryMatch
    eligibility_status: KnockoutStatus
    knockout_status: KnockoutStatus
    knockouts: list[KnockoutCheck]
    resume_match: ResumeMatchSummary

    matched_requirements: list[str]
    missing_requirements: list[str]
    unknown_requirements: list[str]
    warnings: list[str]
    reasons: list[str]
    human_review_required: bool
