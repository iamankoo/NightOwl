import uuid

from app.agents.schemas.question_answer import AnswerSource, QuestionCategory
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.deterministic_answers import try_deterministic_answer
from app.models.achievement import Achievement
from app.models.candidate_profile import CandidateProfile
from app.models.certification import Certification
from app.models.education import EducationEntry
from app.models.school_education import SchoolEducation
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


def make_education(**overrides) -> EducationEntry:
    defaults = dict(
        id=uuid.uuid4(),
        institution="MIT",
        degree="BSc Computer Science",
        specialization=None,
        start_year=None,
        graduation_year=2024,
        cgpa=9.1,
        gpa=None,
        percentage=None,
        achievements=None,
        coursework=None,
        description=None,
    )
    defaults.update(overrides)
    return EducationEntry(**defaults)


def make_school(**overrides) -> SchoolEducation:
    defaults = dict(
        id=uuid.uuid4(),
        school="Delhi Public School",
        board="CBSE",
        class_level="12th",
        passing_year=2020,
        percentage=92.5,
        cgpa=None,
    )
    defaults.update(overrides)
    return SchoolEducation(**defaults)


def make_skill(name: str) -> Skill:
    return Skill(id=uuid.uuid4(), name=name, category=None)


def test_email_answered_from_profile():
    profile = make_profile(email="ada@example.com")
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "What is your email?", QuestionCategory.PERSONAL_INFORMATION, context
    )
    assert result == ("ada@example.com", AnswerSource.PROFILE)


def test_full_name_composed_from_first_middle_last():
    profile = make_profile(first_name="Ada", middle_name="Augusta", last_name="Lovelace")
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "What is your full name?", QuestionCategory.PERSONAL_INFORMATION, context
    )
    assert result == ("Ada Augusta Lovelace", AnswerSource.PROFILE)


def test_graduation_year_answered_from_latest_education():
    profile = make_profile()
    older = make_education(graduation_year=2018)
    newer = make_education(graduation_year=2024)
    context = CandidateContext(profile=profile, education=[older, newer])
    result = try_deterministic_answer(
        "What is your graduation year?", QuestionCategory.EDUCATION, context
    )
    assert result == ("2024", AnswerSource.EDUCATION)


def test_cgpa_gpa_percentage_are_never_cross_converted():
    profile = make_profile()
    education = make_education(cgpa=9.1, gpa=None, percentage=None)
    context = CandidateContext(profile=profile, education=[education])

    cgpa_result = try_deterministic_answer("What is your CGPA?", QuestionCategory.EDUCATION, context)
    assert cgpa_result == ("9.1", AnswerSource.EDUCATION)

    # GPA was never provided - must not be invented from the CGPA value.
    gpa_result = try_deterministic_answer("What is your GPA?", QuestionCategory.EDUCATION, context)
    assert gpa_result is None

    percentage_result = try_deterministic_answer(
        "What is your percentage?", QuestionCategory.EDUCATION, context
    )
    assert percentage_result is None


def test_school_percentage_answered_from_latest_school_record():
    profile = make_profile()
    school = make_school(percentage=92.5)
    context = CandidateContext(profile=profile, school_education=[school])
    result = try_deterministic_answer(
        "What is your Class 12 percentage?", QuestionCategory.SCHOOL_EDUCATION, context
    )
    assert result == ("92.5", AnswerSource.EDUCATION)


def test_github_answered_from_profile():
    profile = make_profile(github="https://github.com/ada")
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "What is your GitHub?", QuestionCategory.LINKS, context
    )
    assert result == ("https://github.com/ada", AnswerSource.PROFILE)


def test_address_location_prefers_specific_field_over_generic_location():
    profile = make_profile(location="Bengaluru", city="Bengaluru", country="India")
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "What country are you in?", QuestionCategory.ADDRESS_LOCATION, context
    )
    assert result == ("India", AnswerSource.PROFILE)


def test_skills_answered_from_skill_table():
    profile = make_profile()
    context = CandidateContext(profile=profile, skills=[make_skill("Python"), make_skill("SQL")])
    result = try_deterministic_answer(
        "Which programming languages do you know?", QuestionCategory.TECHNICAL_SKILLS, context
    )
    assert result == ("Python, SQL", AnswerSource.SKILLS)


def test_certifications_answered_from_certification_table():
    profile = make_profile()
    cert = Certification(
        id=uuid.uuid4(),
        name="AWS Certified Developer",
        issuing_organization="Amazon",
        issue_date=None,
        expiration_date=None,
        credential_id=None,
        credential_url=None,
    )
    context = CandidateContext(profile=profile, certifications=[cert])
    result = try_deterministic_answer(
        "Which certifications do you have?", QuestionCategory.CERTIFICATIONS, context
    )
    assert result == ("AWS Certified Developer", AnswerSource.PROFILE)


def test_career_goals_answered_from_profile():
    profile = make_profile(long_term_goal="Become a distinguished engineer.")
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "Where do you see yourself in 5 years?", QuestionCategory.CAREER_GOALS, context
    )
    assert result == ("Become a distinguished engineer.", AnswerSource.PROFILE)


def test_achievements_answered_from_achievement_table():
    profile = make_profile()
    achievement = Achievement(
        id=uuid.uuid4(),
        title="Website Development Competition — 1st Place",
        organization="IIIT Manipur",
        description=None,
        metrics=None,
        achieved_date=None,
    )
    context = CandidateContext(profile=profile, achievements=[achievement])
    result = try_deterministic_answer(
        "What is your biggest achievement?", QuestionCategory.ACHIEVEMENTS, context
    )
    assert result == ("Website Development Competition — 1st Place (IIIT Manipur)", AnswerSource.PROFILE)


def test_achievements_returns_none_when_empty():
    profile = make_profile()
    context = CandidateContext(profile=profile, achievements=[])
    result = try_deterministic_answer(
        "What is your biggest achievement?", QuestionCategory.ACHIEVEMENTS, context
    )
    assert result is None


def test_returns_none_when_field_missing():
    profile = make_profile(email=None)
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "What is your email?", QuestionCategory.PERSONAL_INFORMATION, context
    )
    assert result is None


def test_returns_none_when_no_education_entries():
    profile = make_profile()
    context = CandidateContext(profile=profile, education=[])
    result = try_deterministic_answer(
        "What is your graduation year?", QuestionCategory.EDUCATION, context
    )
    assert result is None


def test_returns_none_for_category_with_no_deterministic_rule():
    profile = make_profile()
    context = CandidateContext(profile=profile)
    result = try_deterministic_answer(
        "Why do you want this job?", QuestionCategory.MOTIVATION, context
    )
    assert result is None
