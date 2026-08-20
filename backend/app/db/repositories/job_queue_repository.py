"""Data access for the job queue. Not the generic CRUDRepository (see
generic.py's docstring for why) - this entity has real query needs
(oldest-pending, active-duplicate lookup, creation ordering) beyond
plain list/get/create/update/delete.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_queue_item import ACTIVE_STATUSES, JobQueueItem, QueueStatus


async def list_all(db: AsyncSession) -> list[JobQueueItem]:
    result = await db.execute(select(JobQueueItem).order_by(JobQueueItem.sequence.asc()))
    return list(result.scalars().all())


async def get(db: AsyncSession, item_id: uuid.UUID) -> JobQueueItem | None:
    result = await db.execute(select(JobQueueItem).where(JobQueueItem.id == item_id))
    return result.scalar_one_or_none()


async def find_active_by_normalized_url(db: AsyncSession, normalized_url: str) -> JobQueueItem | None:
    """An existing queue item for this URL that is still pending,
    in-flight, or already successfully submitted/completed - used to
    reject an accidental duplicate queue submission (see section 3 of the
    Phase 6A spec)."""
    result = await db.execute(
        select(JobQueueItem)
        .where(JobQueueItem.normalized_url == normalized_url)
        .where(JobQueueItem.status.in_([s.value for s in ACTIVE_STATUSES]))
        .order_by(JobQueueItem.sequence.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def find_next_pending(db: AsyncSession) -> JobQueueItem | None:
    """Atomically CLAIMS the oldest PENDING item - not just a plain read.
    `SELECT ... FOR UPDATE SKIP LOCKED` (MySQL 8+) row-locks the candidate
    row and commits it to PROCESSING within this same call, so a second,
    concurrent call (e.g. two near-simultaneous
    POST /api/jobs/queue/process-next requests - see the Phase 6F
    concurrency audit) can never observe or claim the same row: it either
    skips the locked row and claims a different PENDING item, or finds
    none and returns None. Without FOR UPDATE, two plain SELECTs could
    both read the same still-PENDING row before either commits a status
    change, double-processing the same job.
    """
    result = await db.execute(
        select(JobQueueItem)
        .where(JobQueueItem.status == "pending")
        .order_by(JobQueueItem.sequence.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    item = result.scalar_one_or_none()
    if item is None:
        return None
    item.status = QueueStatus.PROCESSING
    await db.commit()
    await db.refresh(item)
    return item


async def create(db: AsyncSession, **fields) -> JobQueueItem:
    obj = JobQueueItem(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: JobQueueItem, **fields) -> JobQueueItem:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj


async def delete(db: AsyncSession, obj: JobQueueItem) -> None:
    await db.delete(obj)
    await db.commit()
