"""AI (Ollama) routes. No prompt-building, HTTP-to-Ollama, or scoring
logic lives here - see app/agents/services/*."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.clients.ollama_client import OllamaClient
from app.agents.schemas.candidate_context import CandidateContextDebugView
from app.agents.schemas.cover_letter import CoverLetter, CoverLetterLength, CoverLetterStyle
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.question_answer import AnswerLength, QuestionAnswer
from app.agents.schemas.resume_match import MatchResumesResult
from app.agents.schemas.status import AIStatus
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.context_loader import load_candidate_context
from app.agents.services.cover_letter_generator import CoverLetterGenerator
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.agents.services.resume_matcher import ResumeMatcher
from app.api.deps import (
    get_candidate_context_service,
    get_cover_letter_generator,
    get_job_analyzer,
    get_ollama_client,
    get_question_answerer,
    get_resume_matcher,
)
from app.db.session import get_db
from app.services import resume_service
from app.services.resume_service import ResumeNotFoundError

router = APIRouter(prefix="/ai", tags=["ai"])


class AnalyzeJobRequest(BaseModel):
    job_description: str = Field(min_length=1)


async def _resolve_resume(db: AsyncSession, resume_id: uuid.UUID | None):
    if resume_id is None:
        return None
    try:
        return await resume_service.get_resume(db, resume_id)
    except ResumeNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Resume {resume_id} not found",
        )


@router.get("/status", response_model=AIStatus)
async def ai_status(client: OllamaClient = Depends(get_ollama_client)) -> AIStatus:
    available = await client.is_available()
    models = await client.list_models() if available else []
    return AIStatus(
        ollama_available=available,
        configured_model=client.model,
        model_available=client.model in models,
        available_models=models,
    )


@router.post("/analyze-job", response_model=JobAnalysis)
async def analyze_job(
    payload: AnalyzeJobRequest,
    analyzer: JobAnalyzer = Depends(get_job_analyzer),
) -> JobAnalysis:
    if not payload.job_description.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="job_description must not be empty",
        )
    return await analyzer.analyze(payload.job_description)


@router.post("/match-resumes", response_model=MatchResumesResult)
async def match_resumes(
    payload: AnalyzeJobRequest,
    db: AsyncSession = Depends(get_db),
    analyzer: JobAnalyzer = Depends(get_job_analyzer),
    matcher: ResumeMatcher = Depends(get_resume_matcher),
) -> MatchResumesResult:
    if not payload.job_description.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="job_description must not be empty",
        )
    job_analysis = await analyzer.analyze(payload.job_description)
    resumes = await resume_service.list_resumes(db)
    return await matcher.match_all(job_analysis, resumes)


class AnswerQuestionRequest(BaseModel):
    question: str = Field(min_length=1)
    job_description: str | None = None
    resume_id: uuid.UUID | None = None
    answer_length: AnswerLength = AnswerLength.MEDIUM
    form_context: str | None = None


@router.post("/answer-question", response_model=QuestionAnswer)
async def answer_question(
    payload: AnswerQuestionRequest,
    db: AsyncSession = Depends(get_db),
    answerer: QuestionAnswerer = Depends(get_question_answerer),
) -> QuestionAnswer:
    resume = await _resolve_resume(db, payload.resume_id)
    context = await load_candidate_context(db, resume)
    return await answerer.answer(
        db,
        payload.question,
        context,
        answer_length=payload.answer_length,
        job_description=payload.job_description,
        form_context=payload.form_context,
    )


@router.get("/candidate-context", response_model=CandidateContextDebugView)
async def candidate_context_debug(
    db: AsyncSession = Depends(get_db),
    context_service: CandidateContextService = Depends(get_candidate_context_service),
) -> CandidateContextDebugView:
    """Development/debug view of the assembled Candidate Context (Phase
    7B). Read-only, and deliberately excludes DOB/address/phone/email/
    salary/work-authorization, raw resume text, and any credential/token
    data - see CandidateContextDebugView's docstring. Not a public,
    unauthenticated dump of the full profile: this dev server has no
    external auth boundary in any phase so far (same as every other /api/*
    route here), but the response shape itself carries no secrets."""
    context = await context_service.build_context(db)
    resumes = await resume_service.list_resumes(db)
    availability = await context_service.get_availability_summary(db)
    conflicts = await context_service.detect_conflicts(db, context)
    return context_service.build_debug_view(context, resumes, availability, conflicts)


class GenerateCoverLetterRequest(BaseModel):
    job_description: str = Field(min_length=1)
    resume_id: uuid.UUID | None = None
    style: CoverLetterStyle = CoverLetterStyle.PROFESSIONAL
    length: CoverLetterLength = CoverLetterLength.STANDARD


@router.post("/generate-cover-letter", response_model=CoverLetter)
async def generate_cover_letter(
    payload: GenerateCoverLetterRequest,
    db: AsyncSession = Depends(get_db),
    generator: CoverLetterGenerator = Depends(get_cover_letter_generator),
) -> CoverLetter:
    resume = await _resolve_resume(db, payload.resume_id)
    context = await load_candidate_context(db, resume)
    return await generator.generate(
        payload.job_description, context, style=payload.style, length=payload.length
    )
