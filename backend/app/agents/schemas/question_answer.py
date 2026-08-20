"""Structured application-question answering.

LLMAnswerDraft is the only part that comes from Ollama - a single call,
used only when a deterministic profile/resume/answer-bank/knockout lookup
couldn't answer the question (see app.agents.services.question_answerer).
It explicitly self-reports has_sufficient_information so the service can
route to human review instead of accepting a guess; QuestionAnswer.confidence
is presented as a strong signal, not treated as certainty.

QuestionCategory is deliberately broad (taxonomy informed by NightOwl/
masterquestion.txt's 55 real-world application-question categories) but
not exhaustive - OTHER is the fallback for anything unrecognized, and the
resolution pipeline never refuses to handle a question just because its
category is OTHER. A few of masterquestion.txt's sections (e.g.
"Internship-specific", "Fresher-specific", "Student-specific",
"Resume/CV" upload prompts) are deliberately not separate enum values
here - they're phrasing variants of EDUCATION/EXPERIENCE/INTERNSHIP or are
file-upload prompts outside this text-answering API's scope, not
distinct *answer-resolution* categories.
"""
import enum

from pydantic import BaseModel, Field


class QuestionCategory(str, enum.Enum):
    PERSONAL_INFORMATION = "personal_information"
    ADDRESS_LOCATION = "address_location"
    LINKS = "links"
    RESUME_DOCUMENTS = "resume_documents"
    EDUCATION = "education"
    SCHOOL_EDUCATION = "school_education"
    ACADEMIC_ELIGIBILITY = "academic_eligibility"
    EXPERIENCE = "experience"
    INTERNSHIP = "internship"
    TECHNICAL_SKILLS = "technical_skills"
    AI_ML = "ai_ml"
    PROJECTS = "projects"
    CODING_DSA = "coding_dsa"
    JOB_PREFERENCES = "job_preferences"
    AVAILABILITY = "availability"
    RELOCATION = "relocation"
    WORK_AUTHORIZATION = "work_authorization"
    SALARY = "salary"
    NOTICE_PERIOD = "notice_period"
    COMPANY_SPECIFIC = "company_specific"
    ROLE_SPECIFIC = "role_specific"
    COMPANY_VALUES = "company_values"
    BEHAVIORAL = "behavioral"
    LEADERSHIP = "leadership"
    TEAMWORK = "teamwork"
    STRENGTHS = "strengths"
    WEAKNESSES = "weaknesses"
    CAREER_GOALS = "career_goals"
    HIGHER_EDUCATION = "higher_education"
    CERTIFICATIONS = "certifications"
    ACHIEVEMENTS = "achievements"
    EXTRACURRICULAR = "extracurricular"
    OPEN_SOURCE = "open_source"
    RESEARCH = "research"
    PUBLICATIONS = "publications"
    MOTIVATION = "motivation"
    SENSITIVE = "sensitive"
    BACKGROUND_VERIFICATION = "background_verification"
    LEGAL_COMPLIANCE = "legal_compliance"
    CONFLICT_OF_INTEREST = "conflict_of_interest"
    PREVIOUS_APPLICATION = "previous_application"
    REFERRAL = "referral"
    PRODUCT_BUSINESS = "product_business"
    STARTUP = "startup"
    REMOTE_WORK = "remote_work"
    OFFICE_HYBRID = "office_hybrid"
    SHIFT_TIMING = "shift_timing"
    LANGUAGES = "languages"
    SITUATIONAL = "situational"
    APPLICATION_ESSAY = "application_essay"
    EMPLOYMENT_OFFER = "employment_offer"
    REFERENCES = "references"
    FINAL_DECLARATION = "final_declaration"
    KNOCKOUT = "knockout"
    RESUME_SPECIFIC = "resume_specific"
    OTHER = "other"
    HUMAN_REVIEW = "human_review"


class AnswerSource(str, enum.Enum):
    PROFILE = "profile"
    EDUCATION = "education"
    EXPERIENCE = "experience"
    INTERNSHIP = "internship"
    PROJECT = "project"
    SKILLS = "skills"
    RESUME = "resume"
    ANSWER_BANK = "answer_bank"
    # Phase 7B: an aggregated, evidence-based deterministic answer spanning
    # more than one Knowledge Base table at once (skills + experience +
    # projects) - e.g. "Do you have experience with FastAPI?". Distinct
    # from the single-table sources above so the evidence trail stays
    # explainable; see CandidateContextService.resolve_technology_question.
    CANDIDATE_CONTEXT = "candidate_context"
    JOB_CONTEXT = "job_context"
    LLM = "llm"
    HUMAN_REQUIRED = "human_required"


class AnswerLength(str, enum.Enum):
    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class LLMAnswerDraft(BaseModel):
    """What we ask Ollama to produce for a contextual (non-deterministic)
    question, grounded only in the supplied candidate/job context."""

    answer: str
    confidence: float = Field(ge=0, le=1)
    has_sufficient_information: bool
    reason: str | None = None


class QuestionAnswer(BaseModel):
    question: str
    normalized_question: str
    category: QuestionCategory
    answer: str | None
    source: AnswerSource
    confidence: float = Field(ge=0, le=1)
    requires_human_review: bool
    reason: str | None = None
