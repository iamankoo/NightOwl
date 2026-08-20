"""Phase 7B - CandidateContextService tests.

Covers: complete/empty context, missing individual fields, conflicting
values, structured-fact-beats-AI, boolean exact-match questions, no
inference from missing skills/technologies, education/CGPA conditional
behavior, availability (reusing the real CandidateAvailabilityService
against the real seeded rules), role priority, resume role-focus
signals, source traceability, and sensitive-data minimization for AI
context. Gmail/WhatsApp/outreach/JobProcessor regressions are covered by
the existing suites for those modules (run as part of the full backend
test run), not duplicated here.
"""
import uuid

import httpx

from app.agents.clients.ollama_client import OllamaClient
from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.agents.schemas.candidate_context import ContextSourceType
from app.agents.schemas.question_answer import AnswerSource, QuestionCategory
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.candidate_context_service import (
    CandidateContextService,
    resume_role_focus,
)
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.models.achievement import Achievement
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.candidate_profile import CandidateProfile
from app.models.education import EducationEntry
from app.models.experience import ExperienceEntry, ExperienceType
from app.models.project import Project
from app.models.resume import ExtractionStatus, Resume
from app.models.skill import Skill


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(
        id=uuid.uuid4(),
        first_name=None,
        middle_name=None,
        last_name=None,
        preferred_name=None,
        email=None,
        phone=None,
        gender=None,
        nationality=None,
        location=None,
        address=None,
        permanent_address=None,
        city=None,
        state=None,
        country=None,
        postal_code=None,
        github=None,
        linkedin=None,
        portfolio=None,
        leetcode=None,
        hackerrank=None,
        kaggle=None,
        preferred_roles=[],
        preferred_locations=[],
        remote_preference=None,
        relocation_preference=None,
        work_authorization=None,
        availability=None,
        earliest_joining_date=None,
        notice_period=None,
        preferred_duration=None,
        notice_period_days=None,
        notice_period_unit=None,
        immediate_joiner=None,
        preferred_start_time=None,
        expected_salary=None,
        expected_stipend=None,
        current_compensation=None,
        currency=None,
        salary_flexible=None,
        short_term_goal=None,
        long_term_goal=None,
        preferred_career_paths=[],
        areas_of_interest=[],
    )
    defaults.update(overrides)
    return CandidateProfile(**defaults)


def make_skill(name: str) -> Skill:
    return Skill(id=uuid.uuid4(), name=name, category=None)


def make_project(**overrides) -> Project:
    defaults = dict(
        id=uuid.uuid4(),
        name="DeepLens",
        description=None,
        problem_solved=None,
        link=None,
        github_url=None,
        live_url=None,
        technologies=[],
        architecture=None,
        responsibilities=None,
        challenges=None,
    )
    defaults.update(overrides)
    return Project(**defaults)


def make_experience(**overrides) -> ExperienceEntry:
    defaults = dict(
        id=uuid.uuid4(),
        experience_type=ExperienceType.INTERNSHIP,
        company="Codec Technologies",
        title="Artificial Intelligence Intern",
        location=None,
        start_date="May 2026",
        end_date="Jul 2026",
        description=None,
    )
    defaults.update(overrides)
    return ExperienceEntry(**defaults)


def make_education(**overrides) -> EducationEntry:
    defaults = dict(
        id=uuid.uuid4(),
        institution="IIIT Manipur",
        degree="B.Tech",
        specialization="Computer Science & Engineering",
        start_year=2023,
        graduation_year=2027,
        cgpa=6.0,
        gpa=None,
        percentage=None,
        achievements=None,
        coursework=None,
        description=None,
    )
    defaults.update(overrides)
    return EducationEntry(**defaults)


def make_resume(**overrides) -> Resume:
    defaults = dict(
        id=uuid.uuid4(),
        original_filename="resume.pdf",
        display_name="AI/ML Engineer Resume",
        file_path="x.pdf",
        file_type="pdf",
        file_size=100,
        extracted_text=None,
        extraction_status=ExtractionStatus.SUCCESS,
        extraction_error=None,
    )
    defaults.update(overrides)
    return Resume(**defaults)


def make_answerer(handler, context_service=None) -> QuestionAnswerer:
    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    analyzer = JobAnalyzer(client)
    return QuestionAnswerer(OllamaAnswerProvider(client), analyzer, context_service)


def refusing_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError("Ollama should not be called for this question")


# --------------------------------------------------------------------
# A/B. Complete / empty candidate context
# --------------------------------------------------------------------

def test_complete_context_has_data_and_renders_every_section():
    profile = make_profile(first_name="Aniket", last_name="Raj")
    context = CandidateContext(
        profile=profile,
        education=[make_education()],
        experience=[make_experience()],
        projects=[make_project(technologies=["Python", "FastAPI"])],
        skills=[make_skill("Python")],
        achievements=[Achievement(id=uuid.uuid4(), title="1st Place", organization="IIIT Manipur", metrics=None, achieved_date=None)],
    )
    assert context.has_any_data() is True
    text = context.as_prompt_text()
    assert "IIIT Manipur" in text
    assert "Codec Technologies" in text
    assert "DeepLens" in text
    assert "Python" in text
    assert "1st Place" in text


def test_empty_context_has_no_data():
    context = CandidateContext(profile=make_profile())
    assert context.has_any_data() is False
    assert context.as_prompt_text() == "No candidate information available."


# --------------------------------------------------------------------
# D. Conflict detection
# --------------------------------------------------------------------

async def test_detect_conflicts_reports_phone_mismatch_and_resolves_to_profile(db_session, storage):
    from app.services import resume_service
    from app.services.resume_service import ResumeUpload
    from tests.helpers import make_minimal_pdf

    profile = make_profile(phone="+91 7900905797", email="sm.aniketraj@gmail.com")
    resume = await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(
            filename="r.pdf",
            content=make_minimal_pdf("Contact: +91-9999999999 sm.aniketraj@gmail.com"),
        ),
    )
    context = CandidateContext(profile=profile, resume=resume)
    service = CandidateContextService()

    conflicts = await service.detect_conflicts(db_session, context)

    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert conflict.field == "phone"
    assert conflict.value_a == "+91 7900905797"
    assert conflict.resolved_value == "+91 7900905797"
    assert "candidate_profile" in conflict.resolution


async def test_detect_conflicts_no_conflict_when_phone_matches_with_different_formatting(db_session, storage):
    from app.services import resume_service
    from app.services.resume_service import ResumeUpload
    from tests.helpers import make_minimal_pdf

    profile = make_profile(phone="+91 7900905797")
    await resume_service.upload_resume(
        db_session,
        storage,
        ResumeUpload(filename="r.pdf", content=make_minimal_pdf("Phone: +91-7900905797")),
    )
    context = CandidateContext(profile=profile)
    service = CandidateContextService()

    conflicts = await service.detect_conflicts(db_session, context)

    assert conflicts == []


# --------------------------------------------------------------------
# E/F/G/H/I. Structured fact / Answer Bank beats AI; boolean evidence;
# missing fact -> human review; never infer False.
# --------------------------------------------------------------------

async def test_technology_question_answered_yes_from_skills_never_calls_ollama(db_session):
    context = CandidateContext(profile=make_profile(), skills=[make_skill("FastAPI")])
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "Do you have experience with FastAPI?", context)

    assert result.answer == "Yes"
    assert result.source == AnswerSource.CANDIDATE_CONTEXT
    assert result.requires_human_review is False


async def test_technology_question_answered_yes_from_project_evidence(db_session):
    context = CandidateContext(
        profile=make_profile(),
        projects=[make_project(name="Loco Pilot", technologies=["LangGraph", "MCP"])],
    )
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "Have you used LangGraph?", context)

    assert result.answer == "Yes"
    assert result.source == AnswerSource.CANDIDATE_CONTEXT


async def test_technology_question_with_no_evidence_requires_human_review_not_false(db_session):
    context = CandidateContext(profile=make_profile(), skills=[make_skill("Python")])
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "Do you have experience with Java?", context)

    assert result.answer == "Unknown"
    assert result.answer != "No"
    assert result.requires_human_review is True
    assert result.source == AnswerSource.HUMAN_REQUIRED


async def test_years_of_experience_question_never_calculated_requires_review(db_session):
    context = CandidateContext(
        profile=make_profile(),
        skills=[make_skill("FastAPI")],
        experience=[make_experience()],
    )
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "How many years of FastAPI experience do you have?", context)

    assert result.requires_human_review is True
    assert result.answer == "Unknown"


async def test_answer_bank_still_wins_over_technology_evidence(db_session):
    from app.schemas.answer_bank import AnswerBankCreate
    from app.services import answer_bank_service

    await answer_bank_service.create_answer(
        db_session,
        AnswerBankCreate(
            question="Do you have experience with FastAPI?",
            answer="Yes, extensively - see my projects.",
            category=None,
            tags=[],
        ),
    )
    context = CandidateContext(profile=make_profile(), skills=[make_skill("FastAPI")])
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "Do you have experience with FastAPI?", context)

    assert result.source == AnswerSource.ANSWER_BANK
    assert result.answer == "Yes, extensively - see my projects."


# --------------------------------------------------------------------
# J/K. Education resolution + CGPA conditional behavior
# --------------------------------------------------------------------

async def test_cgpa_question_answered_deterministically(db_session):
    context = CandidateContext(profile=make_profile(), education=[make_education(cgpa=6.0)])
    answerer = make_answerer(refusing_handler)

    result = await answerer.answer(db_session, "What is your CGPA?", context)

    assert result.answer == "6.0"
    assert result.requires_human_review is False


def test_percentage_question_with_only_cgpa_stored_is_never_deterministically_converted():
    from app.agents.services.deterministic_answers import try_deterministic_answer

    context = CandidateContext(profile=make_profile(), education=[make_education(cgpa=6.0, percentage=None)])

    # The one field actually stored (CGPA) is answered directly...
    cgpa_result = try_deterministic_answer("What is your CGPA?", QuestionCategory.EDUCATION, context)
    assert cgpa_result == ("6.0", AnswerSource.EDUCATION)

    # ...but percentage was never stored, so it must come back None (i.e.
    # "try the next priority tier", eventually human review/AI) rather
    # than a value silently converted from the 6.0 CGPA.
    percentage_result = try_deterministic_answer("What is your percentage?", QuestionCategory.EDUCATION, context)
    assert percentage_result is None


# --------------------------------------------------------------------
# L. Availability - reuses the REAL CandidateAvailabilityService against
# the real seeded rules (never deleted by the test-isolation fixture).
# --------------------------------------------------------------------

async def test_availability_snapshot_matches_seeded_rules(db_session):
    service = CandidateContextService()
    summary = await service.get_availability_summary(db_session)

    by_key = {(item.opportunity_type, item.work_mode): item for item in summary}

    internship = by_key[(OpportunityType.INTERNSHIP.value, WorkMode.UNSPECIFIED.value)]
    assert internship.available is True
    assert internship.availability_date is None

    remote = by_key[(OpportunityType.FULL_TIME.value, WorkMode.REMOTE.value)]
    assert remote.available is True
    assert remote.availability_date is None

    onsite = by_key[(OpportunityType.FULL_TIME.value, WorkMode.ON_SITE.value)]
    assert str(onsite.availability_date) == "2026-12-15"

    assert (OpportunityType.FULL_TIME.value, WorkMode.HYBRID.value) not in by_key


# --------------------------------------------------------------------
# M. Role priority preserved
# --------------------------------------------------------------------

def test_preferred_roles_order_is_preserved_in_debug_view():
    roles = ["AI Engineer", "AI/ML Engineer", "Software Engineer / SDE"]
    profile = make_profile(preferred_roles=roles)
    context = CandidateContext(profile=profile)
    service = CandidateContextService()

    view = service.build_debug_view(context, resumes=[], availability=[], conflicts=[])

    assert view.preferred_roles == roles


# --------------------------------------------------------------------
# N. Resume role-focus signals (contextual only)
# --------------------------------------------------------------------

def test_resume_role_focus_known_display_names():
    assert resume_role_focus(make_resume(display_name="AI/ML Engineer Resume")) == [
        "AI Engineer", "AI/ML Engineer", "ML Engineer", "GenAI Engineer", "LLM Engineer",
    ]
    assert resume_role_focus(make_resume(display_name="Software Engineer Resume")) == [
        "Software Engineer", "SDE", "Backend Engineer", "Python Developer",
    ]


def test_resume_role_focus_unknown_display_name_returns_empty_never_guessed():
    assert resume_role_focus(make_resume(display_name="Some Other Resume")) == []


# --------------------------------------------------------------------
# Q. Source traceability
# --------------------------------------------------------------------

def test_technology_evidence_carries_source_traceability():
    skill = make_skill("MongoDB")
    project = make_project(name="AIVOA", technologies=["MongoDB"])
    context = CandidateContext(profile=make_profile(), skills=[skill], projects=[project])
    service = CandidateContextService()

    evidence = service.find_technology_evidence(context, "MongoDB")

    sources = {(e.source, e.value, e.source_id) for e in evidence}
    assert (ContextSourceType.SKILL, "MongoDB", str(skill.id)) in sources
    assert (ContextSourceType.PROJECT, "AIVOA", str(project.id)) in sources
    for fact in evidence:
        assert fact.confidence == "verified"


# --------------------------------------------------------------------
# R. Sensitive-data minimization in as_prompt_text
# --------------------------------------------------------------------

def test_prompt_text_never_includes_sensitive_fields():
    from datetime import date

    profile = make_profile(
        first_name="Aniket",
        date_of_birth=date(2004, 9, 25),
        address="Veer Apartment, Ward 8, Mehrauli, New Delhi",
        phone="+91 7900905797",
        email="sm.aniketraj@gmail.com",
        expected_salary="20 LPA",
        work_authorization="Indian citizen",
    )
    context = CandidateContext(profile=profile)

    text = context.as_prompt_text()

    for sensitive in ("2004", "Mehrauli", "7900905797", "sm.aniketraj", "20 LPA", "Indian citizen"):
        assert sensitive not in text


# --------------------------------------------------------------------
# S. AI receives only relevant context (minimized for technical categories)
# --------------------------------------------------------------------

def test_minimized_context_excludes_education_and_certifications_for_technical_category():
    from app.models.certification import Certification

    profile = make_profile(first_name="Aniket")
    context = CandidateContext(
        profile=profile,
        education=[make_education(institution="IIIT Manipur")],
        certifications=[Certification(id=uuid.uuid4(), name="NPTEL - Business Analytics", issuing_organization="NPTEL", issue_date=None, expiration_date=None, credential_id=None, credential_url=None)],
        skills=[make_skill("Python")],
        projects=[make_project(name="DeepLens", technologies=["Python"])],
    )
    service = CandidateContextService()

    minimized = service.build_context_text_for_category(context, QuestionCategory.TECHNICAL_SKILLS)
    full = service.build_context_text_for_category(context, QuestionCategory.MOTIVATION)

    assert "IIIT Manipur" not in minimized
    assert "NPTEL" not in minimized
    assert "Python" in minimized
    assert "DeepLens" in minimized

    assert "IIIT Manipur" in full
    assert "NPTEL" in full
