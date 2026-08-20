import uuid

from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.knockout_evaluator import evaluate_knockout, is_knockout_question
from app.models.candidate_profile import CandidateProfile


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


def make_job_analysis(**overrides) -> JobAnalysis:
    defaults = dict(
        job_title="Backend Engineer",
        company="Acme",
        location=None,
        employment_type=None,
        experience_level=None,
        required_skills=[],
        preferred_skills=[],
        responsibilities=[],
        qualifications=[],
        education_requirements=[],
        keywords=[],
        raw_description="A job description.",
    )
    defaults.update(overrides)
    return JobAnalysis(**defaults)


def test_is_knockout_question_detects_eligibility_gate_shape():
    assert is_knockout_question("Are you willing to relocate?")
    assert is_knockout_question("Are you legally authorized to work in this country?")
    assert is_knockout_question("Do you meet the minimum educational requirement?")
    assert not is_knockout_question("Describe your most significant project.")


def test_relocation_answered_deterministically_from_profile():
    context = CandidateContext(profile=make_profile(relocation_preference="yes"))
    result = evaluate_knockout("Are you willing to relocate?", context, None)
    assert result == ("Yes", False, None)


def test_relocation_unknown_when_not_on_file():
    context = CandidateContext(profile=make_profile(relocation_preference=None))
    answer, requires_review, reason = evaluate_knockout("Are you willing to relocate?", context, None)
    assert answer == "Unknown"
    assert requires_review is True
    assert reason


def test_work_authorization_returns_stored_fact():
    context = CandidateContext(profile=make_profile(work_authorization="US Citizen"))
    result = evaluate_knockout("Are you legally authorized to work in this country?", context, None)
    assert result == ("US Citizen", False, None)


def test_backlogs_always_unknown_never_guessed():
    # There is no backlog field anywhere in the schema - must never be
    # answered "No" just because it's not tracked.
    context = CandidateContext(profile=make_profile())
    answer, requires_review, reason = evaluate_knockout(
        "Do you have any active backlogs?", context, None
    )
    assert answer == "Unknown"
    assert requires_review is True


def test_education_requirement_unknown_without_job_description():
    context = CandidateContext(profile=make_profile())
    answer, requires_review, reason = evaluate_knockout(
        "Do you meet the minimum educational requirement?", context, None
    )
    assert answer == "Unknown"
    assert requires_review is True


def test_education_requirement_yes_when_job_states_none():
    context = CandidateContext(profile=make_profile())
    job = make_job_analysis(education_requirements=[])
    answer, requires_review, reason = evaluate_knockout(
        "Do you meet the minimum educational requirement?", context, job
    )
    assert answer == "Yes"
    assert requires_review is False


def test_education_requirement_never_answered_yes_or_no_when_ambiguous():
    # A real requirement was stated - NightOwl must not guess a
    # yes/no verdict by comparing it against stored records.
    context = CandidateContext(profile=make_profile())
    job = make_job_analysis(education_requirements=["Bachelor's degree in CS"])
    answer, requires_review, reason = evaluate_knockout(
        "Do you meet the minimum educational requirement?", context, job
    )
    assert answer == "Unknown"
    assert requires_review is True


def test_unrecognized_knockout_topic_returns_none():
    context = CandidateContext(profile=make_profile())
    result = evaluate_knockout("Are you willing to do something unusual?", context, None)
    assert result is None
