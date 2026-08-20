"""Phase 7C - JobMatchingService tests.

Covers role/skill/experience/education/employment-type/work-mode/
location/availability/salary/knockout/resume/overall-recommendation
matching, plus security (no sensitive data leak, no auto-application).
Uses real database fixtures (db_session) only where the existing
CandidateAvailabilityService genuinely needs the database (real seeded
availability rules) - everything else is pure in-memory, same pattern as
tests/test_deterministic_answers.py and tests/test_resume_matcher.py.
"""
import json
import uuid
from datetime import date

import httpx
import pytest

from app.agents.clients.ollama_client import OllamaClient
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.job_match import KnockoutStatus, MatchStatus, Recommendation
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.job_matching_service import (
    JobMatchingService,
    match_education,
    match_employment_type,
    match_experience,
    match_location,
    match_role,
    match_salary,
    match_skills,
    match_work_mode,
    normalize_skill_name,
    parse_start_date_requirement,
)
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.models.candidate_profile import CandidateProfile
from app.models.education import EducationEntry
from app.models.experience import ExperienceEntry, ExperienceType
from app.models.project import Project
from app.models.resume import ExtractionStatus, Resume
from app.models.skill import Skill

WEIGHTS = ScoringWeights(required_skills=0.40, preferred_skills=0.15, experience=0.20, education=0.10, role_relevance=0.15)

PREFERRED_ROLES = [
    "AI Engineer", "AI/ML Engineer", "Software Engineer / SDE", "Full Stack Engineer",
    "Backend Engineer", "Python Developer", "Data Engineer", "Data Scientist",
]


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(
        id=uuid.uuid4(),
        first_name="Aniket", middle_name=None, last_name="Raj", preferred_name=None,
        email="sm.aniketraj@gmail.com", phone="+91 7900905797", gender=None, nationality=None,
        location="Delhi, India", address=None, permanent_address=None, city=None, state=None,
        country="India", postal_code=None, github=None, linkedin=None, portfolio=None,
        leetcode=None, hackerrank=None, kaggle=None,
        preferred_roles=list(PREFERRED_ROLES), preferred_locations=["Anywhere in India"],
        remote_preference="flexible", relocation_preference=None, work_authorization=None,
        availability=None, earliest_joining_date=None, notice_period=None, preferred_duration=None,
        notice_period_days=None, notice_period_unit=None, immediate_joiner=None, preferred_start_time=None,
        expected_salary="₹20,00,000 per year (₹20 LPA)", expected_stipend=None, current_compensation=None,
        currency="INR", salary_flexible=None, short_term_goal=None, long_term_goal=None,
        preferred_career_paths=[], areas_of_interest=[],
    )
    defaults.update(overrides)
    return CandidateProfile(**defaults)


def make_education(**overrides) -> EducationEntry:
    defaults = dict(
        id=uuid.uuid4(), institution="IIIT Manipur", degree="B.Tech",
        specialization="Computer Science & Engineering", start_year=2023, graduation_year=2027,
        cgpa=6.0, gpa=None, percentage=None, achievements=None, coursework=None, description=None,
    )
    defaults.update(overrides)
    return EducationEntry(**defaults)


def make_skill(name: str) -> Skill:
    return Skill(id=uuid.uuid4(), name=name, category=None)


def make_project(**overrides) -> Project:
    defaults = dict(
        id=uuid.uuid4(), name="DeepLens", description=None, problem_solved=None, link=None,
        github_url=None, live_url=None, technologies=[], architecture=None, responsibilities=None, challenges=None,
    )
    defaults.update(overrides)
    return Project(**defaults)


def make_experience(**overrides) -> ExperienceEntry:
    defaults = dict(
        id=uuid.uuid4(), experience_type=ExperienceType.INTERNSHIP, company="Codec Technologies",
        title="Artificial Intelligence Intern", location=None, start_date="May 2026", end_date="Jul 2026", description=None,
    )
    defaults.update(overrides)
    return ExperienceEntry(**defaults)


def make_resume(**overrides) -> Resume:
    defaults = dict(
        id=uuid.uuid4(), original_filename="resume.pdf", display_name="AI/ML Engineer Resume",
        file_path="x.pdf", file_type="pdf", file_size=100,
        extracted_text="Python FastAPI LangGraph MongoDB Docker",
        extraction_status=ExtractionStatus.SUCCESS, extraction_error=None,
    )
    defaults.update(overrides)
    return Resume(**defaults)


def make_job_analysis(**overrides) -> JobAnalysis:
    defaults = dict(
        job_title="Backend Engineer", company="Acme", location="Bengaluru, India",
        employment_type="Full-time", experience_level=None, required_skills=["Python"],
        preferred_skills=[], responsibilities=[], qualifications=[], education_requirements=[],
        keywords=[], raw_description="A job description.",
    )
    defaults.update(overrides)
    return JobAnalysis(**defaults)


def full_context(**profile_overrides) -> CandidateContext:
    return CandidateContext(
        profile=make_profile(**profile_overrides),
        education=[make_education()],
        experience=[
            make_experience(company="Amdox Technologies", title="Web Developer Intern", start_date="Feb 2026", end_date="Apr 2026"),
            make_experience(company="Codec Technologies", title="Artificial Intelligence Intern"),
            make_experience(company="Ramyoz Solutions", title="App Developer Intern", location="Punjab", start_date="Jun 2026", end_date="Aug 2026"),
        ],
        skills=[make_skill(n) for n in ("Python", "FastAPI", "LangGraph", "MongoDB", "Docker", "React")],
        projects=[
            make_project(name="DeepLens", technologies=["Python", "FastAPI", "LangGraph"]),
            make_project(name="Loco Pilot", technologies=["Python", "FastAPI", "MCP"]),
        ],
    )


def make_matcher(experience=0.8, education=1.0, role_relevance=0.8, reasoning="Solid.") -> ResumeMatcher:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": json.dumps({
            "experience_match_score": experience, "education_match_score": education,
            "role_relevance_score": role_relevance, "reasoning": reasoning,
        })})
    client = OllamaClient(base_url="http://fake-ollama:11434", model="test-model", transport=httpx.MockTransport(handler))
    return ResumeMatcher(client, WEIGHTS)


def make_service(resume_matcher: ResumeMatcher | None = None) -> JobMatchingService:
    return JobMatchingService(resume_matcher or make_matcher(), CandidateContextService())


# --------------------------------------------------------------------
# ROLE MATCHING
# --------------------------------------------------------------------

@pytest.mark.parametrize("title, expected_role", [
    ("Generative AI Engineer", "AI Engineer"),
    ("Software Development Engineer", "Software Engineer / SDE"),
    ("Backend Python Engineer", "Backend Engineer"),
    ("Data Scientist — NLP/LLM", "Data Scientist"),
    ("Full Stack Developer", "Full Stack Engineer"),
])
def test_role_matching_detects_signal_from_title(title, expected_role):
    ja = make_job_analysis(job_title=title)
    result = match_role(ja, PREFERRED_ROLES)
    assert result.status == MatchStatus.MATCH
    assert expected_role in result.matched_roles


def test_role_matching_python_developer_signal():
    ja = make_job_analysis(job_title="Python Developer")
    result = match_role(ja, PREFERRED_ROLES)
    assert "Python Developer" in result.matched_roles
    assert result.best_priority_rank == PREFERRED_ROLES.index("Python Developer") + 1


def test_role_matching_data_engineer_signal():
    ja = make_job_analysis(job_title="Data Engineer")
    result = match_role(ja, PREFERRED_ROLES)
    assert "Data Engineer" in result.matched_roles


def test_role_matching_unrelated_role_is_mismatch_not_rejected_elsewhere():
    ja = make_job_analysis(job_title="Sales Manager", responsibilities=["Manage a sales team"])
    result = match_role(ja, PREFERRED_ROLES)
    assert result.status == MatchStatus.MISMATCH


def test_role_matching_no_title_or_responsibilities_is_unknown():
    ja = make_job_analysis(job_title=None, responsibilities=[])
    result = match_role(ja, PREFERRED_ROLES)
    assert result.status == MatchStatus.UNKNOWN


def test_ai_engineer_ranked_above_data_scientist():
    ai_rank = match_role(make_job_analysis(job_title="AI Engineer"), PREFERRED_ROLES).best_priority_rank
    ds_rank = match_role(make_job_analysis(job_title="Data Scientist"), PREFERRED_ROLES).best_priority_rank
    assert ai_rank < ds_rank


# --------------------------------------------------------------------
# SKILL MATCHING
# --------------------------------------------------------------------

def test_skill_matching_exact_match():
    context = full_context()
    ja = make_job_analysis(required_skills=["Python", "FastAPI"], preferred_skills=["Docker"])
    result = match_skills(ja, context, CandidateContextService())
    assert result.status == MatchStatus.MATCH
    assert result.required_coverage == 1.0
    assert result.matched_required == ["Python", "FastAPI"]


def test_skill_matching_normalized_equivalents():
    assert normalize_skill_name("JS") == "javascript"
    assert normalize_skill_name("Postgres") == "postgresql"
    context = CandidateContext(profile=make_profile(), skills=[make_skill("PostgreSQL")])
    ja = make_job_analysis(required_skills=["Postgres"])
    result = match_skills(ja, context, CandidateContextService())
    assert result.matched_required == ["Postgres"]


def test_skill_matching_missing_required_skill_not_fabricated():
    context = CandidateContext(profile=make_profile(), skills=[make_skill("Python")])
    ja = make_job_analysis(required_skills=["Python", "Kubernetes"])
    result = match_skills(ja, context, CandidateContextService())
    assert result.missing_required == ["Kubernetes"]
    assert result.status == MatchStatus.PARTIAL


def test_skill_matching_missing_preferred_skill_does_not_cause_mismatch():
    context = CandidateContext(profile=make_profile(), skills=[make_skill("Python"), make_skill("FastAPI")])
    ja = make_job_analysis(required_skills=["Python", "FastAPI"], preferred_skills=["Redis"])
    result = match_skills(ja, context, CandidateContextService())
    assert result.status == MatchStatus.MATCH
    assert result.missing_preferred == ["Redis"]


def test_skill_matching_ambiguous_compound_skill_marked_unknown_not_missing():
    context = CandidateContext(profile=make_profile(), skills=[make_skill("Python")])
    ja = make_job_analysis(required_skills=["Python", "AWS/Azure/GCP"])
    result = match_skills(ja, context, CandidateContextService())
    assert "AWS/Azure/GCP" in result.unknown_skills
    assert "AWS/Azure/GCP" not in result.missing_required


# --------------------------------------------------------------------
# EXPERIENCE MATCHING
# --------------------------------------------------------------------

def test_experience_internship_only_candidate_matches_entry_level_job():
    context = full_context()
    ja = make_job_analysis(experience_level="Entry level, fresher welcome")
    result = match_experience(ja, context)
    assert result.status == MatchStatus.MATCH


def test_experience_professional_requirement_with_only_internships_is_mismatch_never_claims_years():
    context = full_context()
    ja = make_job_analysis(qualifications=["2+ years of professional experience required"])
    result = match_experience(ja, context)
    assert result.status == MatchStatus.MISMATCH
    assert "2" in result.reason
    assert "no verified full-time" in result.reason.lower()


def test_experience_project_evidence_is_not_counted_as_professional_experience():
    # Even with strong project evidence, a professional-years requirement
    # must not be satisfied by project/internship experience.
    context = full_context()
    ja = make_job_analysis(qualifications=["3+ years professional experience"], required_skills=["FastAPI"])
    exp_result = match_experience(ja, context)
    assert exp_result.status == MatchStatus.MISMATCH


def test_experience_unsupported_years_requirement_with_full_time_history_is_unknown():
    context = full_context()
    context.experience.append(make_experience(experience_type=ExperienceType.FULL_TIME, company="X", title="Engineer"))
    ja = make_job_analysis(qualifications=["1+ years professional experience"])
    result = match_experience(ja, context)
    assert result.status == MatchStatus.UNKNOWN


# --------------------------------------------------------------------
# EDUCATION MATCHING
# --------------------------------------------------------------------

def test_education_degree_match():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Bachelor's degree required"])
    result = match_education(ja, context, None)
    assert result.status == MatchStatus.MATCH


def test_education_degree_mismatch_masters_required():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Master's degree required"])
    result = match_education(ja, context, None)
    assert result.status == MatchStatus.MISMATCH


def test_education_cgpa_requirement_satisfied():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Minimum CGPA 5.0"])
    result = match_education(ja, context, None)
    assert result.cgpa_requirement_met is True


def test_education_cgpa_requirement_failed_never_converted_to_percentage():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Minimum CGPA 7.0"])
    result = match_education(ja, context, None)
    assert result.cgpa_requirement_met is False
    assert result.status == MatchStatus.MISMATCH
    assert "percentage" not in result.reason.lower() or "never converted" in result.reason.lower()


def test_education_no_cgpa_requirement_is_not_applicable_field():
    context = full_context()
    ja = make_job_analysis(education_requirements=[])
    result = match_education(ja, context, None)
    assert result.cgpa_requirement_met is None
    assert result.status == MatchStatus.NOT_APPLICABLE


def test_education_currently_pursuing_is_compatible():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Currently pursuing Bachelor's degree"])
    result = match_education(ja, context, None)
    assert result.status == MatchStatus.MATCH


def test_education_degree_completed_before_joining_flagged_when_undetermined():
    context = full_context()
    ja = make_job_analysis(education_requirements=["Degree completed prior to joining"])
    result = match_education(ja, context, date(2026, 6, 1))
    assert result.status == MatchStatus.UNKNOWN


# --------------------------------------------------------------------
# EMPLOYMENT TYPE
# --------------------------------------------------------------------

def test_employment_type_internship_compatible():
    result, opp = match_employment_type(make_job_analysis(employment_type="Internship"))
    assert result.status == MatchStatus.MATCH


def test_employment_type_full_time_compatible():
    result, opp = match_employment_type(make_job_analysis(employment_type="Full-time"))
    assert result.status == MatchStatus.MATCH


def test_employment_type_part_time_is_unknown_not_rejected():
    result, opp = match_employment_type(make_job_analysis(employment_type="Part-time"))
    assert result.status == MatchStatus.UNKNOWN


# --------------------------------------------------------------------
# WORK MODE
# --------------------------------------------------------------------

@pytest.mark.parametrize("location", ["Remote", "Hybrid - Bengaluru", "On-site, Delhi"])
def test_work_mode_all_accepted(location):
    result, mode = match_work_mode(make_job_analysis(location=location))
    assert result.status == MatchStatus.MATCH


# --------------------------------------------------------------------
# LOCATION
# --------------------------------------------------------------------

def test_location_india_generic():
    assert match_location(make_job_analysis(location="India")).status == MatchStatus.MATCH


def test_location_specific_indian_city():
    assert match_location(make_job_analysis(location="Bengaluru")).status == MatchStatus.MATCH


def test_location_outside_india_explicit():
    result = match_location(make_job_analysis(location="USA", raw_description="Must be located outside India."))
    assert result.status == MatchStatus.MISMATCH


def test_location_ambiguous():
    result = match_location(make_job_analysis(location="Remote", raw_description="A remote-friendly role."))
    assert result.status == MatchStatus.UNKNOWN


# --------------------------------------------------------------------
# START-DATE PARSING
# --------------------------------------------------------------------

def test_start_date_immediate():
    req = parse_start_date_requirement("Join immediately.", date(2026, 1, 1))
    assert req.immediate is True
    assert req.date_ == date(2026, 1, 1)


def test_start_date_relative_days():
    req = parse_start_date_requirement("Joining in 30 days.", date(2026, 1, 1))
    assert req.date_ == date(2026, 1, 31)


def test_start_date_explicit_month():
    req = parse_start_date_requirement("Start date: January 2027", date(2026, 1, 1))
    assert req.date_ == date(2027, 1, 1)


def test_start_date_flexible():
    req = parse_start_date_requirement("Flexible start date.", date(2026, 1, 1))
    assert req.date_ is None
    assert req.ambiguous is False


def test_start_date_ambiguous():
    req = parse_start_date_requirement("Start date to be discussed later.", date(2026, 1, 1))
    assert req.ambiguous is True


# --------------------------------------------------------------------
# SALARY
# --------------------------------------------------------------------

def test_salary_above_expectation():
    ja = make_job_analysis(raw_description="Compensation: 25 LPA")
    result = match_salary(ja, "20 LPA")
    assert result.status == MatchStatus.MATCH


def test_salary_equal_expectation():
    ja = make_job_analysis(raw_description="Compensation: 20 LPA")
    result = match_salary(ja, "20 LPA")
    assert result.status == MatchStatus.MATCH


def test_salary_below_expectation_flagged_not_rejected():
    ja = make_job_analysis(raw_description="Compensation: 10 LPA")
    result = match_salary(ja, "20 LPA")
    assert result.status == MatchStatus.PARTIAL


def test_salary_missing_is_unknown_not_mismatch():
    ja = make_job_analysis(raw_description="A great opportunity to grow.")
    result = match_salary(ja, "20 LPA")
    assert result.status == MatchStatus.UNKNOWN


def test_salary_overlapping_range_compatible():
    ja = make_job_analysis(raw_description="Salary range: 15-22 LPA")
    result = match_salary(ja, "20 LPA")
    assert result.status == MatchStatus.MATCH


# --------------------------------------------------------------------
# FULL SERVICE INTEGRATION - availability, knockouts, resume, overall
# --------------------------------------------------------------------

async def test_availability_internship_immediate(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(employment_type="Internship", location="Remote")
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.availability_match.status == MatchStatus.MATCH
    assert result.availability_match.candidate_available_from is None


async def test_availability_full_time_remote_immediate(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(employment_type="Full-time", location="Remote")
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.availability_match.status == MatchStatus.MATCH


async def test_availability_full_time_onsite_before_dec_15_2026_is_mismatch(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(
        employment_type="Full-time", location="On-site, Delhi",
        raw_description="Start date: September 2026",
    )
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.availability_match.status == MatchStatus.MISMATCH
    assert result.availability_match.candidate_available_from == "2026-12-15"


async def test_availability_full_time_onsite_after_dec_15_2026_is_match(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(
        employment_type="Full-time", location="On-site, Delhi",
        raw_description="Start date: January 2027",
    )
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.availability_match.status == MatchStatus.MATCH


async def test_availability_hybrid_unresolved_requires_human_review(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(employment_type="Full-time", location="Hybrid, Delhi")
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.availability_match.human_review_required is True
    assert result.human_review_required is True


async def test_december_15_2026_is_database_driven_not_hardcoded(db_session):
    """The date must come from the real candidate_availability_rules row,
    not a literal in job_matching_service.py."""
    import inspect

    from app.agents.services import job_matching_service
    source = inspect.getsource(job_matching_service)
    assert "2026" not in source
    assert "December" not in source


# --------------------------------------------------------------------
# KNOCKOUTS
# --------------------------------------------------------------------

async def test_knockout_pass(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(education_requirements=["Minimum CGPA 5.0"], employment_type="Internship", location="Remote")
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.knockout_status == KnockoutStatus.PASS


async def test_knockout_fail_cgpa(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(education_requirements=["Minimum CGPA 8.0"], employment_type="Internship", location="Remote")
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.knockout_status == KnockoutStatus.FAIL
    assert result.recommendation == Recommendation.NOT_RECOMMENDED
    assert result.overall_score <= 30.0


async def test_knockout_unknown_work_authorization_never_becomes_fail(db_session):
    service = make_service()
    context = full_context()
    ja = make_job_analysis(
        employment_type="Internship", location="Remote",
        raw_description="Candidates must be authorized to work in this country.",
    )
    result = await service.match(db_session, ja, context, [make_resume()])
    assert result.knockout_status == KnockoutStatus.UNKNOWN
    assert result.recommendation != Recommendation.NOT_RECOMMENDED
    assert result.human_review_required is True


# --------------------------------------------------------------------
# RESUME MATCHING (reused, not duplicated)
# --------------------------------------------------------------------

async def test_resume_strong_match_recommended(db_session):
    matcher = make_matcher(experience=0.9, education=0.9, role_relevance=0.9)
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(required_skills=["Python"], employment_type="Internship", location="Remote")
    resumes = [make_resume(display_name="AI/ML Engineer Resume", extracted_text="Python FastAPI LangGraph")]
    result = await service.match(db_session, ja, context, resumes)
    assert result.resume_match.ambiguous is False
    assert result.resume_match.recommended_resume_id == resumes[0].id


async def test_resume_low_confidence_requires_human_review(db_session):
    matcher = make_matcher(experience=0.1, education=0.1, role_relevance=0.1)
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(required_skills=["Kubernetes", "Golang"], employment_type="Internship", location="Remote")
    resumes = [make_resume(display_name="Software Engineer Resume", extracted_text="Unrelated ballet painting")]
    result = await service.match(db_session, ja, context, resumes)
    assert result.resume_match.ambiguous is True
    assert result.human_review_required is True


async def test_resume_ambiguous_close_match_requires_human_review(db_session):
    matcher = make_matcher()
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(required_skills=["Python"], employment_type="Internship", location="Remote")
    resumes = [
        make_resume(display_name="AI/ML Engineer Resume", extracted_text="Python FastAPI"),
        make_resume(display_name="Software Engineer Resume", extracted_text="Python FastAPI"),
    ]
    result = await service.match(db_session, ja, context, resumes)
    assert result.resume_match.ambiguous is True
    assert result.human_review_required is True


async def test_resume_no_suitable_resume_requires_human_review(db_session):
    matcher = make_matcher()
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(employment_type="Internship", location="Remote")
    result = await service.match(db_session, ja, context, [])
    assert result.resume_match.ambiguous is True
    assert result.human_review_required is True


# --------------------------------------------------------------------
# OVERALL RECOMMENDATION
# --------------------------------------------------------------------

async def test_overall_strong_match(db_session):
    matcher = make_matcher(experience=0.9, education=0.9, role_relevance=0.9)
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(
        job_title="AI Engineer", employment_type="Internship", location="Remote, India",
        required_skills=["Python", "FastAPI", "LangGraph"], preferred_skills=["MongoDB"],
        raw_description="AI Engineer internship. Remote, India. Join immediately. Compensation: 20 LPA equivalent stipend.",
    )
    resumes = [make_resume(display_name="AI/ML Engineer Resume", extracted_text="Python FastAPI LangGraph MongoDB")]
    result = await service.match(db_session, ja, context, resumes)
    assert result.recommendation in (Recommendation.STRONG_MATCH, Recommendation.GOOD_MATCH)
    assert result.overall_score > 55


async def test_overall_not_recommended_on_knockout_fail(db_session):
    matcher = make_matcher()
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(
        job_title="AI Engineer", employment_type="Internship", location="Remote",
        required_skills=["Python"], education_requirements=["Minimum CGPA 9.0"],
    )
    resumes = [make_resume(display_name="AI/ML Engineer Resume", extracted_text="Python FastAPI LangGraph")]
    result = await service.match(db_session, ja, context, resumes)
    assert result.recommendation == Recommendation.NOT_RECOMMENDED


async def test_overall_human_review_when_ambiguous(db_session):
    matcher = make_matcher()
    service = make_service(matcher)
    context = full_context()
    ja = make_job_analysis(employment_type="Full-time", location="Hybrid")
    resumes = [make_resume()]
    result = await service.match(db_session, ja, context, resumes)
    assert result.recommendation == Recommendation.HUMAN_REVIEW


# --------------------------------------------------------------------
# SECURITY / DATA MINIMIZATION
# --------------------------------------------------------------------

async def test_match_result_never_exposes_sensitive_profile_fields(db_session):
    service = make_service()
    context = full_context(phone="+91 9999999999", email="secret@example.com", address="123 Secret St")
    ja = make_job_analysis(employment_type="Internship", location="Remote")
    result = await service.match(db_session, ja, context, [make_resume()])

    raw = result.model_dump_json()
    for forbidden in ("9999999999", "secret@example.com", "123 Secret St", "password", "token", "access_token"):
        assert forbidden not in raw


# --------------------------------------------------------------------
# NO-AUTO-APPLICATION RULE
# --------------------------------------------------------------------

async def test_matching_never_touches_job_queue_repository(db_session, monkeypatch):
    from app.db.repositories import job_queue_repository

    def _forbidden(*args, **kwargs):
        raise AssertionError("Matching must never write to the job queue")

    monkeypatch.setattr(job_queue_repository, "save", _forbidden)
    monkeypatch.setattr(job_queue_repository, "create", _forbidden, raising=False)

    service = make_service()
    context = full_context()
    ja = make_job_analysis(employment_type="Internship", location="Remote")
    await service.match(db_session, ja, context, [make_resume()])
    # No assertion error raised above means the queue repository was never touched.


def test_job_matching_service_has_no_send_or_submit_methods():
    forbidden_terms = ("send", "submit", "apply", "queue", "email", "whatsapp")
    public_methods = [m for m in dir(JobMatchingService) if not m.startswith("_")]
    for method in public_methods:
        for term in forbidden_terms:
            assert term not in method.lower(), f"Unexpected method '{method}' on JobMatchingService"
