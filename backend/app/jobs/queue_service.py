"""Business logic for adding to and managing the job queue - URL
normalization, duplicate detection, cancel/retry/delete safety rules.
Route handlers must not contain this logic - see app/api/routes/jobs.py.
"""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import job_queue_repository
from app.jobs import events
from app.jobs.schemas import QueueItemInput, QueueItemRead, QueueSubmissionResultItem
from app.jobs.url_normalizer import InvalidJobURLError, normalize_url
from app.models.job_queue_item import JobQueueItem, QueueInputType, QueueStatus
from app.services import resume_service
from app.services.resume_service import ResumeNotFoundError

_DELETABLE_STATUSES = frozenset(
    {
        QueueStatus.PENDING,
        QueueStatus.CANCELLED,
        QueueStatus.FAILED,
        QueueStatus.SKIPPED,
        QueueStatus.COMPANY_DISCOVERY_REQUIRED,
    }
)
_RESUMABLE_STATUSES = frozenset(
    {QueueStatus.WAITING_FOR_HUMAN, QueueStatus.WAITING_FOR_CAPTCHA, QueueStatus.WAITING_FOR_AUTH}
)


class QueueActionError(Exception):
    """An action isn't valid for the item's current status (e.g.
    cancelling something already processing) - maps to a 400 response."""


async def add_item(db: AsyncSession, item_input: QueueItemInput) -> QueueSubmissionResultItem:
    if item_input.type == QueueInputType.URL:
        try:
            normalized = normalize_url(item_input.value)
        except InvalidJobURLError as exc:
            return QueueSubmissionResultItem(input=item_input, created=False, reason=str(exc))

        existing = await job_queue_repository.find_active_by_normalized_url(db, normalized)
        if existing is not None:
            return QueueSubmissionResultItem(
                input=item_input,
                created=False,
                duplicate_of=existing.id,
                reason=f"An active queue item for this URL already exists (status={existing.status.value}).",
            )

        item = await job_queue_repository.create(
            db,
            input_type=QueueInputType.URL,
            input_value=item_input.value,
            normalized_url=normalized,
            job_url=item_input.value,
            status=QueueStatus.PENDING,
        )
    else:
        item = await job_queue_repository.create(
            db,
            input_type=QueueInputType.COMPANY,
            input_value=item_input.value,
            status=QueueStatus.PENDING,
        )

    events.emit(events.JOB_QUEUED, item.id, input_type=item_input.type.value, value=item_input.value)
    return QueueSubmissionResultItem(input=item_input, created=True, item=QueueItemRead.model_validate(item))


async def add_items(db: AsyncSession, items: list[QueueItemInput]) -> list[QueueSubmissionResultItem]:
    return [await add_item(db, item) for item in items]


_CANCELLABLE_STATUSES = frozenset({QueueStatus.PENDING, QueueStatus.WAITING_FOR_EMAIL_VERIFICATION})


async def cancel_item(db: AsyncSession, item: JobQueueItem) -> JobQueueItem:
    # PENDING (not yet started) plus WAITING_FOR_EMAIL_VERIFICATION (Phase
    # 6C's dashboard explicitly offers a Cancel action while waiting on a
    # verification email - see the /gmail dashboard spec) - never a
    # status that already has an in-flight browser submission.
    if item.status not in _CANCELLABLE_STATUSES:
        raise QueueActionError(
            f"Only PENDING or WAITING_FOR_EMAIL_VERIFICATION items can be cancelled "
            f"(current status: {item.status.value})"
        )
    return await job_queue_repository.save(
        db, item, status=QueueStatus.CANCELLED, completed_at=datetime.utcnow()
    )


async def retry_item(db: AsyncSession, item: JobQueueItem) -> JobQueueItem:
    if item.status != QueueStatus.FAILED:
        raise QueueActionError(f"Only FAILED items can be retried (current status: {item.status.value})")
    return await job_queue_repository.save(
        db,
        item,
        status=QueueStatus.PENDING,
        error_message=None,
        browser_session_id=None,
        started_at=None,
        completed_at=None,
    )


async def delete_item(db: AsyncSession, item: JobQueueItem) -> None:
    if item.status not in _DELETABLE_STATUSES:
        raise QueueActionError(
            f"Cannot delete an item with status {item.status.value!r} - it is active or has a "
            "historical application record. Cancel or wait for it to finish first."
        )
    await job_queue_repository.delete(db, item)


async def override_resume(db: AsyncSession, item: JobQueueItem, resume_id) -> JobQueueItem:
    try:
        resume = await resume_service.get_resume(db, resume_id)
    except ResumeNotFoundError as exc:
        raise QueueActionError(str(exc)) from exc

    return await job_queue_repository.save(
        db,
        item,
        selected_resume_id=resume.id,
        match_score=None,
        match_reasoning="Manually selected by the user, overriding automatic matching.",
    )
