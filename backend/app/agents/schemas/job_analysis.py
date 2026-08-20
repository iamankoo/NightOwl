"""Structured job analysis output.

JobAnalysisExtraction is the schema we ask Ollama to fill in - its JSON
schema is passed as the `format` constraint, and the model's raw JSON
response is validated against it directly. It deliberately excludes the
original description text: LLMs asked to "echo back" a large input can
subtly truncate or paraphrase it, so the caller (JobAnalyzer) attaches the
verbatim input itself afterward, as raw_description on the full
JobAnalysis model, rather than trusting the model to reproduce it.
"""
from pydantic import BaseModel, Field


class JobAnalysisExtraction(BaseModel):
    job_title: str | None = None
    company: str | None = None
    location: str | None = None
    employment_type: str | None = None
    experience_level: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class JobAnalysis(JobAnalysisExtraction):
    raw_description: str
