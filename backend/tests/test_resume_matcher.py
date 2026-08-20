import json
import uuid

import httpx

from app.agents.clients.ollama_client import OllamaClient
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.services.resume_matcher import ResumeMatcher, match_skills
from app.agents.services.scoring import ScoringWeights
from app.models.resume import ExtractionStatus, Resume

WEIGHTS = ScoringWeights(
    required_skills=0.40,
    preferred_skills=0.15,
    experience=0.20,
    education=0.10,
    role_relevance=0.15,
)


def make_resume(text: str | None, name: str = "resume.pdf") -> Resume:
    return Resume(
        id=uuid.uuid4(),
        original_filename=name,
        display_name=name,
        file_path=f"{uuid.uuid4()}.pdf",
        file_type="pdf",
        file_size=100,
        extracted_text=text,
        extraction_status=ExtractionStatus.SUCCESS if text else ExtractionStatus.FAILED,
        extraction_error=None,
    )


def make_job_analysis(**overrides) -> JobAnalysis:
    defaults = dict(
        job_title="Backend Engineer",
        company="Acme",
        location="Remote",
        employment_type="Full-time",
        experience_level="Senior",
        required_skills=["Python", "SQL"],
        preferred_skills=["Docker"],
        responsibilities=[],
        qualifications=[],
        education_requirements=["Bachelor's degree"],
        keywords=[],
        raw_description="A job description.",
    )
    defaults.update(overrides)
    return JobAnalysis(**defaults)


def matcher_with_fixed_assessment(
    experience=0.8, education=1.0, role_relevance=0.7, reasoning="Solid match."
) -> ResumeMatcher:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "response": json.dumps(
                    {
                        "experience_match_score": experience,
                        "education_match_score": education,
                        "role_relevance_score": role_relevance,
                        "reasoning": reasoning,
                    }
                )
            },
        )

    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    return ResumeMatcher(client, WEIGHTS)


def test_match_skills_deterministic_matched_and_missing():
    matched, missing = match_skills(
        ["Python", "SQL", "Kubernetes"], "Experienced with Python and SQL databases."
    )
    assert matched == ["Python", "SQL"]
    assert missing == ["Kubernetes"]


def test_match_skills_avoids_partial_word_false_positive():
    # "Java" must not match inside "JavaScript"
    matched, missing = match_skills(["Java"], "5 years of JavaScript experience")
    assert matched == []
    assert missing == ["Java"]


async def test_match_resume_computes_deterministic_overall_score():
    job = make_job_analysis()
    resume = make_resume("I have 5 years of Python and SQL experience.")
    matcher = matcher_with_fixed_assessment(experience=0.8, education=1.0, role_relevance=0.7)

    result = await matcher.match_resume(job, resume)

    assert result.matched_required_skills == ["Python", "SQL"]
    assert result.missing_required_skills == []
    assert result.matched_preferred_skills == []
    assert result.missing_preferred_skills == ["Docker"]
    # required=1.0*0.40 + preferred=0.0*0.15 + exp=0.8*0.20 + edu=1.0*0.10 + role=0.7*0.15
    # = 0.40 + 0 + 0.16 + 0.10 + 0.105 = 0.765 -> 76.5
    assert result.overall_score == 76.5
    assert result.experience_match == "Meets requirement"


async def test_match_resume_with_no_extracted_text_scores_zero_without_calling_ollama():
    job = make_job_analysis()
    resume = make_resume(None)

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Ollama should not be called for a resume with no text")

    client = OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    matcher = ResumeMatcher(client, WEIGHTS)

    result = await matcher.match_resume(job, resume)

    assert result.overall_score == 0.0
    assert result.missing_required_skills == ["Python", "SQL"]
    assert "no resume text" in result.experience_match.lower()


async def test_match_all_ranks_and_recommends_best_resume():
    job = make_job_analysis()
    strong_resume = make_resume("Python and SQL expert.", name="strong.pdf")
    weak_resume = make_resume("Marketing professional, no tech skills.", name="weak.pdf")
    matcher = matcher_with_fixed_assessment(experience=0.9, education=1.0, role_relevance=0.9)

    result = await matcher.match_all(job, [weak_resume, strong_resume])

    assert result.results[0].resume_id == strong_resume.id
    assert result.recommended_resume_id == strong_resume.id
    assert result.results[0].overall_score >= result.results[1].overall_score


async def test_match_all_with_no_resumes_returns_empty_result():
    job = make_job_analysis()
    matcher = matcher_with_fixed_assessment()

    result = await matcher.match_all(job, [])

    assert result.results == []
    assert result.recommended_resume_id is None
    assert result.message is not None
