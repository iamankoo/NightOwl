"""Business logic for the (singleton) candidate profile."""
import enum

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import profile_repository
from app.models.candidate_profile import CandidateProfile
from app.schemas.profile import CandidateProfileUpdate


async def get_or_create_profile(db: AsyncSession) -> CandidateProfile:
    profile = await profile_repository.get_first_profile(db)
    if profile is not None:
        return profile
    return await profile_repository.create_profile(db)


async def update_profile(
    db: AsyncSession, payload: CandidateProfileUpdate
) -> CandidateProfile:
    profile = await get_or_create_profile(db)

    # mode="python" (the default) keeps date_of_birth as a `date` object for
    # the Date column; only the enum fields need an explicit unwrap since
    # the underlying columns are plain strings.
    data = payload.model_dump()
    for field, value in data.items():
        if isinstance(value, enum.Enum):
            value = value.value
        setattr(profile, field, value)

    return await profile_repository.save_profile(db, profile)
