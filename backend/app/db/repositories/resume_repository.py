"""Data access for resumes. No business logic, storage, or parsing here."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.resume import Resume


async def create_resume(db: AsyncSession, **fields) -> Resume:
    resume = Resume(**fields)
    db.add(resume)
    await db.commit()
    await db.refresh(resume)
    return resume


async def list_resumes(db: AsyncSession) -> list[Resume]:
    result = await db.execute(select(Resume).order_by(Resume.created_at.desc()))
    return list(result.scalars().all())


async def get_resume(db: AsyncSession, resume_id: uuid.UUID) -> Resume | None:
    result = await db.execute(select(Resume).where(Resume.id == resume_id))
    return result.scalar_one_or_none()


async def delete_resume(db: AsyncSession, resume: Resume) -> None:
    await db.delete(resume)
    await db.commit()
