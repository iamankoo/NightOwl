import uuid

from app.agents.services.candidate_context import CandidateContext
from app.models.candidate_profile import CandidateProfile
from app.models.project import Project
from app.models.resume import ExtractionStatus, Resume
from app.models.skill import Skill
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.outreach.template_variables import RecipientInfo, RoleInfo, build_variables


def make_profile(**overrides) -> CandidateProfile:
    defaults = dict(
        id=uuid.uuid4(),
        first_name="Ada",
        last_name="Lovelace",
        preferred_name=None,
        email="ada@example.com",
        phone="+1-555-0100",
        github="https://github.com/ada",
        linkedin="https://linkedin.com/in/ada",
    )
    defaults.update(overrides)
    return CandidateProfile(**defaults)


def test_candidate_variables_come_from_profile_and_skills():
    context = CandidateContext(
        profile=make_profile(),
        skills=[Skill(id=uuid.uuid4(), name="Python", category=None), Skill(id=uuid.uuid4(), name="SQL", category=None)],
    )

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="r@example.com", recruiter_first_name="Alex"),
        role=RoleInfo(company_name="Acme", role_title="Backend Engineer", role_location="Remote"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message="I am currently available immediately.",
        resume=None,
    )

    assert variables["candidate.name"] == "Ada Lovelace"
    assert variables["candidate.email"] == "ada@example.com"
    assert "Python" in variables["candidate.skills"]
    assert "SQL" in variables["candidate.skills"]
    assert variables["company.name"] == "Acme"
    assert variables["role.title"] == "Backend Engineer"
    assert variables["role.work_mode"] == "Remote"
    assert variables["recruiter.first_name"] == "Alex"


def test_recruiter_first_name_falls_back_to_safe_generic_greeting_when_unknown():
    context = CandidateContext(profile=make_profile())

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="r@example.com", recruiter_first_name=None),
        role=RoleInfo(company_name="Acme"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message="",
        resume=None,
    )

    assert variables["recruiter.first_name"] == "there"
    assert variables["recruiter.full_name"] == ""


def test_recruiter_name_is_never_fabricated_beyond_what_was_supplied():
    context = CandidateContext(profile=make_profile())

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="r@example.com", recruiter_first_name=None, recruiter_full_name=None),
        role=RoleInfo(company_name="Acme"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message="",
        resume=None,
    )

    assert variables["recruiter.full_name"] == ""
    assert "Acme" not in variables["recruiter.first_name"]


def test_resume_name_variable_reflects_selected_resume():
    context = CandidateContext(profile=make_profile())
    resume = Resume(
        id=uuid.uuid4(),
        original_filename="ada.pdf",
        display_name="Ada - Backend Resume",
        file_path="ada.pdf",
        file_type="pdf",
        file_size=100,
        extraction_status=ExtractionStatus.SUCCESS,
    )

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="r@example.com"),
        role=RoleInfo(company_name="Acme"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message="",
        resume=resume,
    )

    assert variables["resume.name"] == "Ada - Backend Resume"


def test_projects_are_bounded_and_do_not_include_entire_resume():
    context = CandidateContext(
        profile=make_profile(),
        projects=[
            Project(id=uuid.uuid4(), name=f"Project {i}", description="Did a thing.", technologies=[])
            for i in range(5)
        ],
    )

    variables = build_variables(
        context=context,
        recipient=RecipientInfo(email="r@example.com"),
        role=RoleInfo(company_name="Acme"),
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        availability_message="",
        resume=None,
    )

    assert variables["candidate.projects"].count("Project") == 2
