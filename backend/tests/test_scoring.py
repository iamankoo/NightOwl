from app.agents.services.scoring import (
    ScoringWeights,
    compute_overall_score,
    label_match,
    skill_coverage,
)

WEIGHTS = ScoringWeights(
    required_skills=0.40,
    preferred_skills=0.15,
    experience=0.20,
    education=0.10,
    role_relevance=0.15,
)


def test_skill_coverage_full_and_partial():
    assert skill_coverage(["Python", "SQL"], ["Python", "SQL"]) == 1.0
    assert skill_coverage(["Python"], ["Python", "SQL"]) == 0.5
    assert skill_coverage([], ["Python"]) == 0.0


def test_skill_coverage_no_requirement_is_not_a_penalty():
    assert skill_coverage([], []) == 1.0


def test_compute_overall_score_is_deterministic():
    kwargs = dict(
        required_skills_score=1.0,
        preferred_skills_score=0.5,
        experience_score=0.8,
        education_score=1.0,
        role_relevance_score=0.6,
        weights=WEIGHTS,
    )
    first = compute_overall_score(**kwargs)
    second = compute_overall_score(**kwargs)
    assert first == second


def test_compute_overall_score_matches_hand_calculation():
    score = compute_overall_score(
        required_skills_score=1.0,
        preferred_skills_score=1.0,
        experience_score=1.0,
        education_score=1.0,
        role_relevance_score=1.0,
        weights=WEIGHTS,
    )
    assert score == 100.0

    score_zero = compute_overall_score(
        required_skills_score=0.0,
        preferred_skills_score=0.0,
        experience_score=0.0,
        education_score=0.0,
        role_relevance_score=0.0,
        weights=WEIGHTS,
    )
    assert score_zero == 0.0

    # Only required skills fully met (weight 0.40) -> 40.0
    score_required_only = compute_overall_score(
        required_skills_score=1.0,
        preferred_skills_score=0.0,
        experience_score=0.0,
        education_score=0.0,
        role_relevance_score=0.0,
        weights=WEIGHTS,
    )
    assert score_required_only == 40.0


def test_compute_overall_score_normalizes_misconfigured_weights():
    lopsided = ScoringWeights(
        required_skills=2.0,
        preferred_skills=0,
        experience=0,
        education=0,
        role_relevance=0,
    )
    score = compute_overall_score(
        required_skills_score=1.0,
        preferred_skills_score=0.0,
        experience_score=0.0,
        education_score=0.0,
        role_relevance_score=0.0,
        weights=lopsided,
    )
    assert score == 100.0


def test_label_match_thresholds():
    assert label_match(1.0) == "Meets requirement"
    assert label_match(0.75) == "Meets requirement"
    assert label_match(0.5) == "Partially meets requirement"
    assert label_match(0.0) == "Does not meet requirement"
