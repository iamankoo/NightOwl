"""Data access for the application-history record - the authoritative
source of truth CSV export reads from (see app/api/routes/jobs.py)."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_application import JobApplication


async def list_all(db: AsyncSession) -> list[JobApplication]:
    result = await db.execute(select(JobApplication).order_by(JobApplication.created_at.desc()))
    return list(result.scalars().all())


async def get(db: AsyncSession, application_id: uuid.UUID) -> JobApplication | None:
    result = await db.execute(select(JobApplication).where(JobApplication.id == application_id))
    return result.scalar_one_or_none()


async def get_by_queue_item(db: AsyncSession, queue_item_id: uuid.UUID) -> JobApplication | None:
    result = await db.execute(
        select(JobApplication)
        .where(JobApplication.queue_item_id == queue_item_id)
        .order_by(JobApplication.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def create(db: AsyncSession, **fields) -> JobApplication:
    obj = JobApplication(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: JobApplication, **fields) -> JobApplication:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj
