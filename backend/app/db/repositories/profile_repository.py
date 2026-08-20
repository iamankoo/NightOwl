"""Data access for candidate profiles. No business logic lives here."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate_profile import CandidateProfile


async def get_first_profile(db: AsyncSession) -> CandidateProfile | None:
    result = await db.execute(select(CandidateProfile).limit(1))
    return result.scalar_one_or_none()


async def create_profile(db: AsyncSession, **fields) -> CandidateProfile:
    profile = CandidateProfile(**fields)
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def save_profile(db: AsyncSession, profile: CandidateProfile) -> CandidateProfile:
    await db.commit()
    await db.refresh(profile)
    return profile
