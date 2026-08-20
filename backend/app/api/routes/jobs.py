"""Job queue + application-history HTTP routes. No queueing/processing
logic lives here - see app/jobs/queue_service.py and app/jobs/processor.py.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas.job_match import JobMatchResult
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.job_matching_service import JobMatchingService
from app.api.deps import (
    get_candidate_context_service,
    get_company_discovery_service,
    get_job_analyzer,
    get_job_matching_service,
    get_job_processor,
)
from app.db.repositories import job_application_repository, job_queue_repository
from app.db.session import get_db
from app.discovery.api_schemas import (
    AddDiscoveredJobsRequest,
    CompanyDiscoveryResponse,
    DiscoverCompanyBatchResponse,
    DiscoverCompanyRequest,
)
from app.discovery.company_discovery_service import CompanyDiscoveryService
from app.jobs import queue_service
from app.jobs.csv_export import applications_to_csv
from app.jobs.processor import JobProcessingError, JobProcessor
from app.jobs.queue_service import QueueActionError
from app.jobs.schemas import (
    JobApplicationRead,
    MatchJobRequest,
    QueueItemDetail,
    QueueItemInput,
    QueueItemRead,
    QueueSubmission,
    QueueSubmissionResult,
    SelectResumeRequest,
)
from app.models.job_queue_item import QueueInputType
from app.services import resume_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


async def _get_item_or_404(db: AsyncSession, item_id: uuid.UUID):
    item = await job_queue_repository.get(db, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Queue item {item_id} not found")
    return item


@router.post("/queue", response_model=QueueSubmissionResult, status_code=status.HTTP_201_CREATED)
async def submit_queue_items(
    payload: QueueSubmission, db: AsyncSession = Depends(get_db)
) -> QueueSubmissionResult:
    results = await queue_service.add_items(db, payload.items)
    return QueueSubmissionResult(results=results)


@router.get("/queue", response_model=list[QueueItemRead])
async def list_queue(db: AsyncSession = Depends(get_db)) -> list[QueueItemRead]:
    items = await job_queue_repository.list_all(db)
    return [QueueItemRead.model_validate(item) for item in items]


@router.get("/queue/{item_id}", response_model=QueueItemDetail)
async def get_queue_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> QueueItemDetail:
    item = await _get_item_or_404(db, item_id)
    return QueueItemDetail.model_validate(item)


@router.post("/queue/{item_id}/cancel", response_model=QueueItemRead)
async def cancel_queue_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> QueueItemRead:
    item = await _get_item_or_404(db, item_id)
    try:
        item = await queue_service.cancel_item(db, item)
    except QueueActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return QueueItemRead.model_validate(item)


@router.post("/queue/{item_id}/retry", response_model=QueueItemRead)
async def retry_queue_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> QueueItemRead:
    item = await _get_item_or_404(db, item_id)
    try:
        item = await queue_service.retry_item(db, item)
    except QueueActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return QueueItemRead.model_validate(item)


@router.delete("/queue/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_queue_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> None:
    item = await _get_item_or_404(db, item_id)
    try:
        await queue_service.delete_item(db, item)
    except QueueActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/queue/{item_id}/select-resume", response_model=QueueItemRead)
async def select_resume(
    item_id: uuid.UUID, payload: SelectResumeRequest, db: AsyncSession = Depends(get_db)
) -> QueueItemRead:
    item = await _get_item_or_404(db, item_id)
    try:
        item = await queue_service.override_resume(db, item, payload.resume_id)
    except QueueActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return QueueItemRead.model_validate(item)


@router.post("/queue/process-next", response_model=QueueItemRead | None)
async def process_next(
    db: AsyncSession = Depends(get_db),
    processor: JobProcessor = Depends(get_job_processor),
) -> QueueItemRead | None:
    """Processes exactly one pending queue item (or returns null if the
    queue is empty) - see app/jobs/processor.py for why this is
    one-at-a-time rather than a background worker."""
    item = await processor.process_next(db)
    return QueueItemRead.model_validate(item) if item else None


@router.post("/queue/{item_id}/resume", response_model=QueueItemRead)
async def resume_queue_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    processor: JobProcessor = Depends(get_job_processor),
) -> QueueItemRead:
    """Continues a paused (WAITING_FOR_HUMAN/CAPTCHA/AUTH) item from
    where it left off - the same browser session, never restarted."""
    try:
        item = await processor.resume_item(db, item_id)
    except JobProcessingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return QueueItemRead.model_validate(item)


def _to_discovery_response(result, from_cache: bool | None = None) -> CompanyDiscoveryResponse:
    return CompanyDiscoveryResponse(
        company_name=result.company_name,
        official_domain=result.official_domain,
        careers_url=result.careers_url,
        career_source_type=result.career_source_type,
        confidence=result.confidence,
        discovered_jobs=[
            {
                "title": job.title,
                "location": job.location,
                "employment_type": job.employment_type,
                "job_url": job.job_url,
                "application_url": job.application_url,
                "source": job.source,
                "date_posted": job.date_posted,
            }
            for job in result.discovered_jobs
        ],
        requires_human_review=result.requires_human_review,
        review_reason=result.review_reason,
        candidates=[
            {"title": c.title, "url": c.url, "domain": c.domain, "confidence": c.confidence}
            for c in result.candidates
        ],
        from_cache=result.from_cache,
    )


@router.post("/discover-company", response_model=DiscoverCompanyBatchResponse)
async def discover_company(
    payload: DiscoverCompanyRequest,
    db: AsyncSession = Depends(get_db),
    discovery: CompanyDiscoveryService = Depends(get_company_discovery_service),
) -> DiscoverCompanyBatchResponse:
    """Read-only company/career discovery - never queues or applies to
    anything by itself (see /discover-company/add-to-queue). Multiple
    company_names are processed strictly SEQUENTIALLY, never
    concurrently (see the Phase 6B spec's rate-limiting requirement)."""
    if payload.chosen_domain and len(payload.company_names) != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="chosen_domain can only be used when resolving a single company_names entry.",
        )

    results = []
    for company_name in payload.company_names:
        result = await discovery.discover(
            db, company_name, chosen_domain=payload.chosen_domain, force_refresh=payload.force_refresh
        )
        results.append(_to_discovery_response(result))
    return DiscoverCompanyBatchResponse(results=results)


@router.post("/discover-company/add-to-queue", response_model=QueueSubmissionResult, status_code=status.HTTP_201_CREATED)
async def add_discovered_jobs_to_queue(
    payload: AddDiscoveredJobsRequest, db: AsyncSession = Depends(get_db)
) -> QueueSubmissionResult:
    """Adds user-selected discovered jobs into the EXISTING job queue -
    reuses queue_service.add_items exactly as the manual "Add Jobs" flow
    does, so URL normalization and duplicate-protection are not
    reimplemented here."""
    items = [QueueItemInput(type=QueueInputType.URL, value=url) for url in payload.job_urls]
    results = await queue_service.add_items(db, items)
    return QueueSubmissionResult(results=results)


@router.post("/match", response_model=JobMatchResult)
async def match_job(
    payload: MatchJobRequest,
    db: AsyncSession = Depends(get_db),
    job_analyzer: JobAnalyzer = Depends(get_job_analyzer),
    context_service: CandidateContextService = Depends(get_candidate_context_service),
    matching_service: JobMatchingService = Depends(get_job_matching_service),
) -> JobMatchResult:
    """Phase 7C: an explainable MATCHING DECISION only - never queues,
    applies, submits, or sends anything. Reuses the existing JobAnalyzer
    (same as /api/ai/analyze-job), CandidateContextService (Phase 7B), and
    ResumeMatcher (unchanged) - no duplicate JD extraction or scoring."""
    job_id = None
    if payload.queue_item_id is not None:
        item = await _get_item_or_404(db, payload.queue_item_id)
        if not item.job_description or not item.job_description.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This queue item has no extracted job description yet.",
            )
        description = item.job_description
        job_id = item.id
    elif payload.job_description and payload.job_description.strip():
        description = payload.job_description
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either queue_item_id or job_description.",
        )

    job_analysis = await job_analyzer.analyze(description)
    context = await context_service.build_context(db)
    resumes = await resume_service.list_resumes(db)
    return await matching_service.match(db, job_analysis, context, resumes, job_id=job_id)


@router.get("/applications", response_model=list[JobApplicationRead])
async def list_applications(db: AsyncSession = Depends(get_db)) -> list[JobApplicationRead]:
    applications = await job_application_repository.list_all(db)
    return [JobApplicationRead.model_validate(a) for a in applications]


@router.get("/applications/export.csv", response_class=PlainTextResponse)
async def export_applications_csv(db: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    applications = await job_application_repository.list_all(db)
    csv_text = applications_to_csv(applications)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nightowl_applications.csv"},
    )
