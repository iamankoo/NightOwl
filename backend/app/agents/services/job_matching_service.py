"""JobMatchingService - Phase 7C: Job Matching & Opportunity Intelligence.

Turns an already-extracted/analyzed job (the existing JobAnalysis - see
JobAnalyzer, reused unchanged) plus the candidate's Knowledge Base (the
existing CandidateContext/CandidateContextService - Phase 7B, reused
unchanged) into an explainable JobMatchResult: a RECOMMENDATION only.

    JOB (JobAnalysis, from the existing extraction/analysis pipeline)
            v
    CandidateContextService (Phase 7B)  +  ResumeMatcher (existing)
            v
    JobMatchingService (this module)     <-- deterministic, no new LLM call
            v
    JobMatchResult (role/skill/experience/education/employment-type/
    work-mode/location/availability/salary/knockouts/resume -> overall
    score -> recommendation)

This service NEVER queues a job, submits an application, clicks Apply,
sends an email, sends a WhatsApp message, or creates any record as a
side effect of matching - it is a pure, read-only computation. The only
network/LLM call anywhere in this module is the existing ResumeMatcher's
per-resume assessment call (reused, not duplicated) - role/skill/
experience/education/employment-type/work-mode/location/availability/
salary/knockout logic here is 100% deterministic keyword/regex/lookup
matching, exactly like knockout_evaluator.py and deterministic_answers.py
elsewhere in this codebase.

UNKNOWN is a first-class result everywhere, and is NEVER silently
converted into a mismatch/fail/false - see MatchStatus.UNKNOWN and
KnockoutStatus.UNKNOWN in app/agents/schemas/job_match.py.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.job_match import (
    AvailabilityMatch,
    EducationMatch,
    EmploymentTypeMatch,
    ExperienceMatch,
    JobMatchResult,
    KnockoutCheck,
    KnockoutStatus,
    LocationMatch,
    MatchStatus,
    Recommendation,
    ResumeMatchSummary,
    RoleMatch,
    SalaryMatch,
    SkillMatch,
    WorkModeMatch,
)
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import MIN_CONFIDENT_MATCH_SCORE, MIN_MATCH_MARGIN
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.outreach.availability_service import CandidateAvailabilityService

# ---------------------------------------------------------------------
# Weighted overall-score model (mirrors app/agents/services/scoring.py's
# existing "weighted sum of named, documented components, each 0-1
# before weighting" design - not a new/arbitrary scoring philosophy).
# Every component is scored 0-1 (UNKNOWN/NOT_APPLICABLE both score a
# neutral 0.5/1.0 respectively - see _status_score - so an unresolved
# signal never silently drags the score down as if it were confirmed
# bad, and never silently rounds up as if confirmed good either, except
# NOT_APPLICABLE which mirrors scoring.skill_coverage's existing
# "no stated requirement == fully satisfied" precedent).
# ---------------------------------------------------------------------


@dataclass(frozen=True)
class JobMatchWeights:
    role: float = 0.15
    skill_required: float = 0.20
    skill_preferred: float = 0.05
    experience: float = 0.15
    education: float = 0.10
    availability: float = 0.10
    location_work_mode: float = 0.05
    salary: float = 0.05
    resume: float = 0.15

    def total(self) -> float:
        return (
            self.role + self.skill_required + self.skill_preferred + self.experience
            + self.education + self.availability + self.location_work_mode
            + self.salary + self.resume
        )


DEFAULT_WEIGHTS = JobMatchWeights()

# A confidently-known FAILED knockout must suppress the score, never let
# a high skill/role match "average it out" - see section 18 of the Phase
# 7C spec ("Do not let a weak signal overpower a mandatory knockout").
KNOCKOUT_FAIL_SCORE_CAP = 30.0

# Recommendation thresholds - chosen to mirror the existing resume-match
# confidence threshold (MIN_CONFIDENT_MATCH_SCORE = 35.0, see scoring.py)
# as the floor for "not simply unrecommended", and spaced evenly above
# it. HUMAN_REVIEW and a knockout FAIL both override these thresholds
# entirely - see JobMatchingService.match().
STRONG_MATCH_THRESHOLD = 75.0
GOOD_MATCH_THRESHOLD = 55.0
WEAK_MATCH_THRESHOLD = 35.0

# Resume-selection safety thresholds (MIN_CONFIDENT_MATCH_SCORE,
# MIN_MATCH_MARGIN) are imported above directly from
# app.agents.services.scoring - the same module app/jobs/processor.py
# imports them from too (moved there in Phase 7D specifically to avoid a
# circular import between this module and processor.py) - reused, never
# a second/drifting definition of "confident enough" or "too close to
# call".


def _status_score(status: MatchStatus) -> float:
    return {
        MatchStatus.MATCH: 1.0,
        MatchStatus.PARTIAL: 0.6,
        MatchStatus.MISMATCH: 0.0,
        MatchStatus.UNKNOWN: 0.5,
        MatchStatus.NOT_APPLICABLE: 1.0,
    }[status]


# ---------------------------------------------------------------------
# Skill normalization (Phase 7C section 6) - a small, explicit,
# conservative equivalence table. Deliberately NOT semantic/fuzzy -
# "Python" never implies "Django", "Machine Learning" never implies
# "TensorFlow", "AI" never implies "LangGraph".
# ---------------------------------------------------------------------

_SKILL_EQUIVALENTS: dict[str, str] = {
    "js": "javascript",
    "ts": "typescript",
    "postgres": "postgresql",
    "node": "node.js",
    "nodejs": "node.js",
    "react.js": "react",
    "reactjs": "react",
}


def normalize_skill_name(name: str) -> str:
    key = name.strip().lower()
    return _SKILL_EQUIVALENTS.get(key, key)


def _skill_evidence(context_service: CandidateContextService, context: CandidateContext, skill_name: str) -> list:
    evidence = context_service.find_technology_evidence(context, skill_name)
    canonical = normalize_skill_name(skill_name)
    if not evidence and canonical != skill_name.strip().lower():
        evidence = context_service.find_technology_evidence(context, canonical)
    return evidence


def _split_compound_skill(skill_name: str) -> list[str]:
    """JD skills phrased as "AWS/Azure/GCP" or "React or Vue" name several
    concrete options at once - splitting them out lets a match against any
    ONE option count, while a total miss stays UNKNOWN (Phase 7C section
    6: "if equivalence is uncertain -> mark as unknown") rather than a
    confident MISSING, since we can't be sure the candidate's real tooling
    genuinely lacks every alternative."""
    if "/" in skill_name:
        return [p.strip() for p in skill_name.split("/") if p.strip()]
    if re.search(r"\bor\b", skill_name, re.I):
        return [p.strip() for p in re.split(r"\bor\b", skill_name, flags=re.I) if p.strip()]
    return [skill_name]


# ---------------------------------------------------------------------
# Role signals (Phase 7C section 4) - keyed EXACTLY on the candidate's
# real profile.preferred_roles strings (Phase 7A.3), so priority rank is
# a direct list index lookup, never a second/parallel priority ordering.
# ---------------------------------------------------------------------

ROLE_SIGNALS: dict[str, tuple[str, ...]] = {
    "AI Engineer": ("ai engineer", "generative ai", "genai", "llm engineer", "prompt engineer"),
    "AI/ML Engineer": ("ai/ml engineer", "ml engineer", "machine learning engineer", "applied ai", "applied ml"),
    "Software Engineer / SDE": (
        "software engineer", "software development engineer", " sde", "sde ", "swe",
        "software developer",
    ),
    "Full Stack Engineer": ("full stack", "full-stack", "fullstack"),
    "Backend Engineer": ("backend",),
    "Python Developer": ("python developer", "python engineer"),
    "Data Engineer": ("data engineer",),
    "Data Scientist": ("data scientist", "data science"),
}


def _role_search_text(job_analysis: JobAnalysis) -> str:
    parts = [
        job_analysis.job_title or "",
        " ".join(job_analysis.responsibilities),
        " ".join(job_analysis.required_skills),
        " ".join(job_analysis.qualifications),
    ]
    return " ".join(parts).lower()


def match_role(job_analysis: JobAnalysis, preferred_roles: list[str]) -> RoleMatch:
    text = f" {_role_search_text(job_analysis)} "
    matched: list[str] = []
    for role in preferred_roles:
        signals = ROLE_SIGNALS.get(role, ())
        if any(sig in text for sig in signals):
            matched.append(role)

    if matched:
        best_rank = min(preferred_roles.index(r) for r in matched) + 1
        return RoleMatch(
            status=MatchStatus.MATCH,
            matched_roles=matched,
            best_priority_rank=best_rank,
            reason=f"Job signals align with: {', '.join(matched)} (top priority rank {best_rank}).",
        )

    if not (job_analysis.job_title or job_analysis.responsibilities):
        return RoleMatch(
            status=MatchStatus.UNKNOWN,
            matched_roles=[],
            best_priority_rank=None,
            reason="No job title or responsibilities available to detect a role signal.",
        )

    return RoleMatch(
        status=MatchStatus.MISMATCH,
        matched_roles=[],
        best_priority_rank=None,
        reason="Job title/responsibilities do not signal any of the candidate's preferred roles.",
    )


# ---------------------------------------------------------------------
# Skill matching (Phase 7C sections 5-6)
# ---------------------------------------------------------------------


def match_skills(
    job_analysis: JobAnalysis, context: CandidateContext, context_service: CandidateContextService
) -> SkillMatch:
    matched_required, missing_required, unknown = [], [], []
    for skill in job_analysis.required_skills:
        options = _split_compound_skill(skill)
        hit = any(_skill_evidence(context_service, context, opt) for opt in options)
        if hit:
            matched_required.append(skill)
        elif len(options) > 1:
            unknown.append(skill)
        else:
            missing_required.append(skill)

    matched_preferred, missing_preferred = [], []
    for skill in job_analysis.preferred_skills:
        options = _split_compound_skill(skill)
        hit = any(_skill_evidence(context_service, context, opt) for opt in options)
        if hit:
            matched_preferred.append(skill)
        elif len(options) > 1:
            unknown.append(skill)
        else:
            missing_preferred.append(skill)

    required_total = len(job_analysis.required_skills)
    preferred_total = len(job_analysis.preferred_skills)
    required_coverage = 1.0 if required_total == 0 else len(matched_required) / required_total
    preferred_coverage = 1.0 if preferred_total == 0 else len(matched_preferred) / preferred_total

    if required_total == 0 and preferred_total == 0:
        status = MatchStatus.NOT_APPLICABLE
        reason = "The job listed no required or preferred skills to compare against."
    elif missing_required:
        status = MatchStatus.PARTIAL if matched_required else MatchStatus.MISMATCH
        reason = f"Missing required skill(s): {', '.join(missing_required)}."
    elif matched_required or matched_preferred:
        status = MatchStatus.MATCH
        reason = "All required skills verified" + (
            f"; preferred gap(s): {', '.join(missing_preferred)}." if missing_preferred else "."
        )
    else:
        status = MatchStatus.UNKNOWN
        reason = "Could not verify any listed skill against the candidate's Knowledge Base."

    return SkillMatch(
        status=status,
        required_coverage=round(required_coverage, 2),
        preferred_coverage=round(preferred_coverage, 2),
        matched_required=matched_required,
        missing_required=missing_required,
        matched_preferred=matched_preferred,
        missing_preferred=missing_preferred,
        unknown_skills=unknown,
        reason=reason,
    )


# ---------------------------------------------------------------------
# Experience matching (Phase 7C section 7)
# ---------------------------------------------------------------------

_PROFESSIONAL_YEARS_RE = re.compile(
    r"(\d+)\+?\s*(?:-\s*\d+\s*)?years?\s*(?:of\s*)?(?:professional|full[\s-]?time|industry|work)?\s*experience",
    re.I,
)
_ENTRY_LEVEL_TERMS = ("entry level", "entry-level", "fresher", "no experience required", "0-1 year", "graduate role", "campus")


def match_experience(job_analysis: JobAnalysis, context: CandidateContext) -> ExperienceMatch:
    text = " ".join(
        filter(None, [job_analysis.experience_level, " ".join(job_analysis.qualifications), job_analysis.raw_description])
    ).lower()

    if any(term in text for term in _ENTRY_LEVEL_TERMS):
        return ExperienceMatch(
            status=MatchStatus.MATCH,
            reason="Job is stated as entry-level/fresher-friendly, compatible with the candidate's internship/project experience.",
        )

    years_matches = [int(m.group(1)) for m in _PROFESSIONAL_YEARS_RE.finditer(text)]
    required_years = max(years_matches) if years_matches else 0

    has_full_time = any(e.experience_type.value == "full_time" for e in context.experience)

    if required_years >= 1 and not has_full_time:
        return ExperienceMatch(
            status=MatchStatus.MISMATCH,
            reason=(
                f"Job requires {required_years}+ year(s) of professional experience; the candidate has no "
                "verified full-time/professional experience on file (only internship/project experience) - "
                "years are never fabricated from internship or project dates."
            ),
        )

    if required_years >= 1 and has_full_time:
        return ExperienceMatch(
            status=MatchStatus.UNKNOWN,
            reason=(
                f"Job requires {required_years}+ year(s) of professional experience; the candidate has "
                "full-time experience on file, but no verified duration is stored to confirm the exact figure."
            ),
        )

    return ExperienceMatch(
        status=MatchStatus.NOT_APPLICABLE,
        reason="No specific years-of-professional-experience requirement was detected.",
    )


# ---------------------------------------------------------------------
# Education matching (Phase 7C sections 8-9)
# ---------------------------------------------------------------------

_CGPA_REQUIREMENT_RE = re.compile(r"cgpa\D{0,10}(\d+(?:\.\d+)?)", re.I)
_MASTERS_TERMS = ("master's degree", "masters degree", "m.tech", "msc", "m.sc", "phd", "ph.d")
_BACHELORS_TERMS = ("bachelor", "b.tech", "btech", "undergraduate", "graduate degree")
_DEGREE_COMPLETED_TERMS = ("degree completed", "must have graduated", "completed degree required", "graduated before joining", "prior to joining")
_PURSUING_TERMS = ("pursuing", "final year", "final-year", "currently enrolled", "penultimate year")


def match_education(
    job_analysis: JobAnalysis, context: CandidateContext, requested_start_date: date | None
) -> EducationMatch:
    requirements_text = " ".join(job_analysis.education_requirements).lower()
    latest = max(context.education, key=lambda e: e.graduation_year or 0) if context.education else None

    cgpa_requirement_met: bool | None = None
    cgpa_match = _CGPA_REQUIREMENT_RE.search(requirements_text)
    if cgpa_match and latest is not None and latest.cgpa is not None:
        threshold = float(cgpa_match.group(1))
        cgpa_requirement_met = latest.cgpa >= threshold
        if not cgpa_requirement_met:
            return EducationMatch(
                status=MatchStatus.MISMATCH,
                cgpa_requirement_met=False,
                reason=f"Job requires CGPA >= {threshold}; candidate's stored CGPA is {latest.cgpa} (never converted to/from percentage).",
            )
    elif cgpa_match and (latest is None or latest.cgpa is None):
        return EducationMatch(
            status=MatchStatus.UNKNOWN,
            cgpa_requirement_met=None,
            reason="Job states a CGPA requirement, but no CGPA is on file to compare against.",
        )

    if not requirements_text:
        return EducationMatch(
            status=MatchStatus.NOT_APPLICABLE,
            cgpa_requirement_met=cgpa_requirement_met,
            reason="No education requirement was stated for this job.",
        )

    if latest is None:
        return EducationMatch(
            status=MatchStatus.UNKNOWN,
            cgpa_requirement_met=cgpa_requirement_met,
            reason="Job states an education requirement, but no education record is on file.",
        )

    if any(term in requirements_text for term in _MASTERS_TERMS):
        return EducationMatch(
            status=MatchStatus.MISMATCH,
            cgpa_requirement_met=cgpa_requirement_met,
            reason="Job requires a Master's/PhD-level degree; candidate's highest degree on file is a Bachelor's (B.Tech).",
        )

    if any(term in requirements_text for term in _DEGREE_COMPLETED_TERMS):
        if requested_start_date is not None and latest.graduation_year is not None:
            if requested_start_date.year >= latest.graduation_year:
                return EducationMatch(
                    status=MatchStatus.MATCH,
                    cgpa_requirement_met=cgpa_requirement_met,
                    reason=f"Candidate's expected graduation ({latest.graduation_year}) is on or before the job's requested start ({requested_start_date.year}).",
                )
        return EducationMatch(
            status=MatchStatus.UNKNOWN,
            cgpa_requirement_met=cgpa_requirement_met,
            reason="Job requires a completed degree before joining; whether the candidate's graduation timing satisfies this cannot be determined precisely (only a graduation YEAR is on file).",
        )

    if any(term in requirements_text for term in _BACHELORS_TERMS) or any(term in requirements_text for term in _PURSUING_TERMS):
        return EducationMatch(
            status=MatchStatus.MATCH,
            cgpa_requirement_met=cgpa_requirement_met,
            reason=f"Candidate holds/pursues a Bachelor's degree ({latest.degree or 'degree on file'}), compatible with the stated requirement.",
        )

    return EducationMatch(
        status=MatchStatus.UNKNOWN,
        cgpa_requirement_met=cgpa_requirement_met,
        reason="Education requirement stated but could not be confidently matched against the candidate's record.",
    )


# ---------------------------------------------------------------------
# Employment type / work mode / location (Phase 7C sections 10-12)
# ---------------------------------------------------------------------

_ACCEPTED_EMPLOYMENT_TYPES = {
    OpportunityType.INTERNSHIP: ("internship", "intern"),
    OpportunityType.FULL_TIME: ("full-time", "full time", "fulltime", "permanent"),
}


def match_employment_type(job_analysis: JobAnalysis) -> tuple[EmploymentTypeMatch, OpportunityType | None]:
    text = (job_analysis.employment_type or "").lower()
    for opportunity_type, terms in _ACCEPTED_EMPLOYMENT_TYPES.items():
        if any(term in text for term in terms):
            return (
                EmploymentTypeMatch(status=MatchStatus.MATCH, reason=f"Job employment type '{job_analysis.employment_type}' is accepted ({opportunity_type.value})."),
                opportunity_type,
            )
    if not text:
        return (
            EmploymentTypeMatch(status=MatchStatus.UNKNOWN, reason="Job's employment type was not stated."),
            None,
        )
    return (
        EmploymentTypeMatch(status=MatchStatus.UNKNOWN, reason=f"Job employment type '{job_analysis.employment_type}' is not one the candidate has explicitly confirmed (internship/full-time)."),
        None,
    )


_WORK_MODE_TERMS = {
    WorkMode.REMOTE: ("remote",),
    WorkMode.HYBRID: ("hybrid",),
    WorkMode.ON_SITE: ("on-site", "onsite", "on site", "in-office", "in office"),
}


def _detect_work_mode(job_analysis: JobAnalysis) -> WorkMode | None:
    text = f"{job_analysis.location or ''} {job_analysis.raw_description}".lower()
    for mode, terms in _WORK_MODE_TERMS.items():
        if any(term in text for term in terms):
            return mode
    return None


def match_work_mode(job_analysis: JobAnalysis) -> tuple[WorkModeMatch, WorkMode | None]:
    mode = _detect_work_mode(job_analysis)
    if mode is None:
        return (
            WorkModeMatch(status=MatchStatus.UNKNOWN, detected_work_mode=None, reason="Work mode (remote/hybrid/on-site) could not be determined from the job posting."),
            None,
        )
    return (
        WorkModeMatch(status=MatchStatus.MATCH, detected_work_mode=mode.value, reason=f"Candidate accepts {mode.value} work - compatible as a preference."),
        mode,
    )


_INDIA_SIGNALS = (
    "india", "delhi", "bengaluru", "bangalore", "mumbai", "hyderabad", "pune", "chennai",
    "noida", "gurgaon", "gurugram", "kolkata", "ahmedabad", "remote india",
)
_NON_INDIA_SIGNALS = (
    "outside india", "united states", "usa", " us ", "u.s.", "united kingdom", " uk ",
    "canada", "australia", "germany", "singapore", "uae", "dubai",
)


def match_location(job_analysis: JobAnalysis) -> LocationMatch:
    text = f" {(job_analysis.location or '').lower()} {job_analysis.raw_description.lower()} "

    if "outside india" in text:
        return LocationMatch(status=MatchStatus.MISMATCH, reason="Job explicitly requires a location outside India; candidate's preference is Anywhere in India.")

    if any(sig in text for sig in _INDIA_SIGNALS):
        return LocationMatch(status=MatchStatus.MATCH, reason=f"Job location ('{job_analysis.location}') is within India - compatible with the candidate's Anywhere-in-India preference.")

    if any(sig in text for sig in _NON_INDIA_SIGNALS):
        return LocationMatch(status=MatchStatus.MISMATCH, reason=f"Job location ('{job_analysis.location}') appears to be outside India, with no India signal present.")

    return LocationMatch(status=MatchStatus.UNKNOWN, reason=f"Job location ('{job_analysis.location}') could not be confidently classified as within or outside India.")


# ---------------------------------------------------------------------
# Start-date parsing + availability matching (Phase 7C sections 13-14)
# ---------------------------------------------------------------------

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
_MONTH_YEAR_RE = re.compile(
    r"\b(" + "|".join(_MONTHS) + r")\s+(\d{4})\b", re.I
)
_RELATIVE_DAYS_RE = re.compile(r"(?:joining|start|starting)\s+(?:in\s+)?(\d{1,3})\s+days", re.I)
_IMMEDIATE_TERMS = ("join immediately", "start immediately", "immediate joiner", "asap", "as soon as possible")
_FLEXIBLE_TERMS = ("flexible start date", "flexible joining", "negotiable start date")
_DATE_MENTION_TERMS = ("start date", "joining date", "date of joining", "start by", "join by")


@dataclass
class StartDateRequirement:
    date_: date | None  # None with immediate=False and ambiguous=False means "no constraint stated"
    immediate: bool
    ambiguous: bool


def parse_start_date_requirement(raw_description: str, today: date) -> StartDateRequirement:
    text = raw_description.lower()

    if any(term in text for term in _IMMEDIATE_TERMS):
        return StartDateRequirement(date_=today, immediate=True, ambiguous=False)

    if any(term in text for term in _FLEXIBLE_TERMS):
        return StartDateRequirement(date_=None, immediate=False, ambiguous=False)

    relative = _RELATIVE_DAYS_RE.search(text)
    if relative:
        return StartDateRequirement(date_=today + timedelta(days=int(relative.group(1))), immediate=False, ambiguous=False)

    month_year = _MONTH_YEAR_RE.search(text)
    if month_year:
        month = _MONTHS[month_year.group(1).lower()]
        year = int(month_year.group(2))
        return StartDateRequirement(date_=date(year, month, 1), immediate=False, ambiguous=False)

    if any(term in text for term in _DATE_MENTION_TERMS):
        return StartDateRequirement(date_=None, immediate=False, ambiguous=True)

    return StartDateRequirement(date_=None, immediate=False, ambiguous=False)


async def match_availability(
    db: AsyncSession,
    availability_service: CandidateAvailabilityService,
    job_analysis: JobAnalysis,
    opportunity_type: OpportunityType | None,
    work_mode: WorkMode | None,
    today: date | None = None,
) -> AvailabilityMatch:
    today = today or date.today()

    if opportunity_type is None:
        return AvailabilityMatch(
            status=MatchStatus.UNKNOWN,
            requested_start_date=None,
            candidate_available_from=None,
            human_review_required=True,
            reason="Employment type could not be determined, so availability cannot be evaluated against a specific rule.",
        )

    requirement = parse_start_date_requirement(job_analysis.raw_description, today)
    if requirement.ambiguous:
        return AvailabilityMatch(
            status=MatchStatus.UNKNOWN,
            requested_start_date=None,
            candidate_available_from=None,
            human_review_required=True,
            reason="Job mentions a start/joining date but the requirement could not be parsed unambiguously.",
        )

    result = await availability_service.is_available(
        db, opportunity_type, work_mode or WorkMode.UNSPECIFIED, today=today
    )

    if result.human_review_required:
        return AvailabilityMatch(
            status=MatchStatus.UNKNOWN,
            requested_start_date=requirement.date_.isoformat() if requirement.date_ else None,
            candidate_available_from=None,
            human_review_required=True,
            reason=result.reason,
        )

    if result.availability_date is None:
        return AvailabilityMatch(
            status=MatchStatus.MATCH,
            requested_start_date=requirement.date_.isoformat() if requirement.date_ else None,
            candidate_available_from=None,
            human_review_required=False,
            reason=result.reason,
        )

    if requirement.date_ is None:
        return AvailabilityMatch(
            status=MatchStatus.MATCH,
            requested_start_date=None,
            candidate_available_from=result.availability_date.isoformat(),
            human_review_required=False,
            reason=f"No strict start-date requirement was stated; candidate is available from {result.availability_date.isoformat()}.",
        )

    if requirement.date_ >= result.availability_date:
        return AvailabilityMatch(
            status=MatchStatus.MATCH,
            requested_start_date=requirement.date_.isoformat(),
            candidate_available_from=result.availability_date.isoformat(),
            human_review_required=False,
            reason=f"Candidate is available from {result.availability_date.isoformat()}, on or before the job's requested start.",
        )

    return AvailabilityMatch(
        status=MatchStatus.MISMATCH,
        requested_start_date=requirement.date_.isoformat(),
        candidate_available_from=result.availability_date.isoformat(),
        human_review_required=False,
        reason=f"Candidate is not available until {result.availability_date.isoformat()}, after the job's requested start of {requirement.date_.isoformat()}.",
    )


# ---------------------------------------------------------------------
# Salary matching (Phase 7C section 15) - INR LPA only, never converted.
# ---------------------------------------------------------------------

_LPA_RANGE_RE = re.compile(r"(?:₹\s*)?(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakh)", re.I)
_LPA_SINGLE_RE = re.compile(r"(?:₹\s*)?(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?\s*per\s*annum)", re.I)


def _parse_lpa(text: str) -> tuple[float, float] | None:
    range_match = _LPA_RANGE_RE.search(text)
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        return (min(low, high), max(low, high))
    single_match = _LPA_SINGLE_RE.search(text)
    if single_match:
        value = float(single_match.group(1))
        return (value, value)
    return None


def match_salary(job_analysis: JobAnalysis, expected_salary_text: str | None) -> SalaryMatch:
    job_range = _parse_lpa(job_analysis.raw_description)
    candidate_lpa = None
    if expected_salary_text:
        parsed = _parse_lpa(expected_salary_text)
        if parsed:
            candidate_lpa = parsed[1]

    if job_range is None:
        return SalaryMatch(
            status=MatchStatus.UNKNOWN,
            job_salary_lpa_min=None,
            job_salary_lpa_max=None,
            candidate_expected_lpa=candidate_lpa,
            reason="No parseable INR salary figure was found in the job posting.",
        )

    if candidate_lpa is None:
        return SalaryMatch(
            status=MatchStatus.UNKNOWN,
            job_salary_lpa_min=job_range[0],
            job_salary_lpa_max=job_range[1],
            candidate_expected_lpa=None,
            reason="Job states a salary, but the candidate's expected salary could not be parsed for comparison.",
        )

    if job_range[1] >= candidate_lpa:
        return SalaryMatch(
            status=MatchStatus.MATCH,
            job_salary_lpa_min=job_range[0],
            job_salary_lpa_max=job_range[1],
            candidate_expected_lpa=candidate_lpa,
            reason=f"Job salary (up to ₹{job_range[1]} LPA) meets or exceeds the candidate's expectation (₹{candidate_lpa} LPA).",
        )

    return SalaryMatch(
        status=MatchStatus.PARTIAL,
        job_salary_lpa_min=job_range[0],
        job_salary_lpa_max=job_range[1],
        candidate_expected_lpa=candidate_lpa,
        reason=f"Job salary (up to ₹{job_range[1]} LPA) is below the candidate's expectation (₹{candidate_lpa} LPA) - flagged, not auto-rejected.",
    )


# ---------------------------------------------------------------------
# Knockouts (Phase 7C section 16)
# ---------------------------------------------------------------------

_WORK_AUTH_TERMS = ("authorized to work", "work authorization", "work visa", "require sponsorship", "legally eligible to work")


def evaluate_knockouts(
    job_analysis: JobAnalysis,
    context: CandidateContext,
    education_match: EducationMatch,
    experience_match: ExperienceMatch,
    location_match: LocationMatch,
) -> list[KnockoutCheck]:
    checks: list[KnockoutCheck] = []
    text = job_analysis.raw_description.lower()

    if education_match.cgpa_requirement_met is False:
        checks.append(KnockoutCheck(requirement="Minimum CGPA threshold", status=KnockoutStatus.FAIL, reason=education_match.reason))
    elif education_match.cgpa_requirement_met is True:
        checks.append(KnockoutCheck(requirement="Minimum CGPA threshold", status=KnockoutStatus.PASS, reason=education_match.reason))

    if education_match.status == MatchStatus.MISMATCH and "master" in education_match.reason.lower():
        checks.append(KnockoutCheck(requirement="Minimum degree level", status=KnockoutStatus.FAIL, reason=education_match.reason))

    if experience_match.status == MatchStatus.MISMATCH:
        checks.append(KnockoutCheck(requirement="Minimum years of professional experience", status=KnockoutStatus.FAIL, reason=experience_match.reason))
    elif experience_match.status == MatchStatus.UNKNOWN:
        checks.append(KnockoutCheck(requirement="Minimum years of professional experience", status=KnockoutStatus.UNKNOWN, reason=experience_match.reason))

    if any(term in text for term in _WORK_AUTH_TERMS):
        if context.profile.work_authorization:
            checks.append(KnockoutCheck(requirement="Work authorization", status=KnockoutStatus.PASS, reason=f"Candidate's work authorization on file: {context.profile.work_authorization}."))
        else:
            checks.append(KnockoutCheck(requirement="Work authorization", status=KnockoutStatus.UNKNOWN, reason="Job requires work authorization confirmation, but none is on file - never assumed either way."))

    if location_match.status == MatchStatus.MISMATCH:
        checks.append(KnockoutCheck(requirement="Location", status=KnockoutStatus.FAIL, reason=location_match.reason))

    return checks


def _aggregate_knockout_status(checks: list[KnockoutCheck]) -> KnockoutStatus:
    if any(c.status == KnockoutStatus.FAIL for c in checks):
        return KnockoutStatus.FAIL
    if any(c.status == KnockoutStatus.UNKNOWN for c in checks):
        return KnockoutStatus.UNKNOWN
    return KnockoutStatus.PASS


# ---------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------


class JobMatchingService:
    """Read-only. Never mutates the Job/JobAnalysis or CandidateContext
    passed in, and never writes to the database, queues a job, or
    triggers an application/email/WhatsApp side effect."""

    def __init__(
        self,
        resume_matcher: ResumeMatcher,
        context_service: CandidateContextService | None = None,
        availability_service: CandidateAvailabilityService | None = None,
        weights: JobMatchWeights = DEFAULT_WEIGHTS,
    ):
        self._resume_matcher = resume_matcher
        self._context_service = context_service or CandidateContextService()
        self._availability_service = availability_service or CandidateAvailabilityService()
        self._weights = weights

    async def match(
        self,
        db: AsyncSession,
        job_analysis: JobAnalysis,
        context: CandidateContext,
        resumes: list,
        job_id=None,
    ) -> JobMatchResult:
        preferred_roles = list(context.profile.preferred_roles or [])

        role_match = match_role(job_analysis, preferred_roles)
        skill_match = match_skills(job_analysis, context, self._context_service)
        experience_match = match_experience(job_analysis, context)
        employment_type_match, opportunity_type = match_employment_type(job_analysis)
        work_mode_match, work_mode = match_work_mode(job_analysis)
        location_match = match_location(job_analysis)
        availability_match = await match_availability(
            db, self._availability_service, job_analysis, opportunity_type, work_mode
        )
        requested_start_date = (
            date.fromisoformat(availability_match.requested_start_date)
            if availability_match.requested_start_date
            else None
        )
        education_match = match_education(job_analysis, context, requested_start_date)
        salary_match = match_salary(job_analysis, context.profile.expected_salary)

        knockouts = evaluate_knockouts(job_analysis, context, education_match, experience_match, location_match)
        knockout_status = _aggregate_knockout_status(knockouts)

        match_result = await self._resume_matcher.match_all(job_analysis, resumes)
        resume_summary = self._summarize_resume_match(match_result)

        component_scores = {
            "role": _status_score(role_match.status) if role_match.status != MatchStatus.NOT_APPLICABLE else 1.0,
            "skill_required": skill_match.required_coverage,
            "skill_preferred": skill_match.preferred_coverage,
            "experience": _status_score(experience_match.status),
            "education": _status_score(education_match.status),
            "availability": _status_score(availability_match.status),
            "location_work_mode": (_status_score(location_match.status) + _status_score(work_mode_match.status)) / 2,
            "salary": _status_score(salary_match.status),
            "resume": (resume_summary.overall_score / 100.0) if resume_summary.overall_score is not None else 0.5,
        }
        w = self._weights
        raw = (
            component_scores["role"] * w.role
            + component_scores["skill_required"] * w.skill_required
            + component_scores["skill_preferred"] * w.skill_preferred
            + component_scores["experience"] * w.experience
            + component_scores["education"] * w.education
            + component_scores["availability"] * w.availability
            + component_scores["location_work_mode"] * w.location_work_mode
            + component_scores["salary"] * w.salary
            + component_scores["resume"] * w.resume
        )
        overall_score = round((raw / w.total()) * 100, 2)

        human_review_required = any(
            [
                knockout_status == KnockoutStatus.UNKNOWN,
                resume_summary.ambiguous,
                availability_match.human_review_required,
                employment_type_match.status == MatchStatus.UNKNOWN,
                location_match.status == MatchStatus.UNKNOWN,
                education_match.status == MatchStatus.UNKNOWN,
                experience_match.status == MatchStatus.UNKNOWN,
            ]
        )

        if knockout_status == KnockoutStatus.FAIL:
            overall_score = min(overall_score, KNOCKOUT_FAIL_SCORE_CAP)
            recommendation = Recommendation.NOT_RECOMMENDED
        elif human_review_required:
            recommendation = Recommendation.HUMAN_REVIEW
        elif overall_score >= STRONG_MATCH_THRESHOLD:
            recommendation = Recommendation.STRONG_MATCH
        elif overall_score >= GOOD_MATCH_THRESHOLD:
            recommendation = Recommendation.GOOD_MATCH
        elif overall_score >= WEAK_MATCH_THRESHOLD:
            recommendation = Recommendation.WEAK_MATCH
        else:
            recommendation = Recommendation.NOT_RECOMMENDED

        matched_requirements = list(skill_match.matched_required) + list(skill_match.matched_preferred)
        missing_requirements = list(skill_match.missing_required)
        unknown_requirements = list(skill_match.unknown_skills)
        warnings = list(skill_match.missing_preferred)
        if salary_match.status == MatchStatus.PARTIAL:
            warnings.append(salary_match.reason)

        reasons = [
            role_match.reason, skill_match.reason, experience_match.reason, education_match.reason,
            employment_type_match.reason, work_mode_match.reason, location_match.reason,
            availability_match.reason, salary_match.reason,
        ]

        confidence = 1.0 - (0.15 * sum(
            1 for status in (
                role_match.status, skill_match.status, experience_match.status, education_match.status,
                employment_type_match.status, work_mode_match.status, location_match.status,
                availability_match.status, salary_match.status,
            ) if status == MatchStatus.UNKNOWN
        ))
        confidence = max(0.0, round(confidence, 2))

        return JobMatchResult(
            job_id=job_id,
            overall_score=overall_score,
            recommendation=recommendation,
            confidence=confidence,
            role_match=role_match,
            skill_match=skill_match,
            experience_match=experience_match,
            education_match=education_match,
            employment_type_match=employment_type_match,
            work_mode_match=work_mode_match,
            location_match=location_match,
            availability_match=availability_match,
            salary_match=salary_match,
            eligibility_status=knockout_status,
            knockout_status=knockout_status,
            knockouts=knockouts,
            resume_match=resume_summary,
            matched_requirements=matched_requirements,
            missing_requirements=missing_requirements,
            unknown_requirements=unknown_requirements,
            warnings=warnings,
            reasons=reasons,
            human_review_required=human_review_required,
        )

    def _summarize_resume_match(self, match_result) -> ResumeMatchSummary:
        if not match_result.results:
            return ResumeMatchSummary(
                recommended_resume_id=None, recommended_resume_name=None, overall_score=None,
                ambiguous=True, reason="No resumes are available to match against.",
            )

        best = match_result.results[0]
        if best.overall_score < MIN_CONFIDENT_MATCH_SCORE:
            return ResumeMatchSummary(
                recommended_resume_id=None, recommended_resume_name=None, overall_score=best.overall_score,
                ambiguous=True, reason="No resume meets the minimum match-confidence threshold.",
            )

        if len(match_result.results) > 1:
            second = match_result.results[1]
            if (best.overall_score - second.overall_score) < MIN_MATCH_MARGIN:
                return ResumeMatchSummary(
                    recommended_resume_id=None, recommended_resume_name=None, overall_score=best.overall_score,
                    ambiguous=True,
                    reason=f"Multiple resumes are close matches ({best.resume_name}: {best.overall_score:.1f}, {second.resume_name}: {second.overall_score:.1f}).",
                )

        return ResumeMatchSummary(
            recommended_resume_id=best.resume_id, recommended_resume_name=best.resume_name,
            overall_score=best.overall_score, ambiguous=False,
            reason=f"{best.resume_name} is the confident best match ({best.overall_score:.1f}).",
        )
