"""Candidate profile HTTP routes. No business logic lives here - see
app/services/profile_service.py."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.profile import CandidateProfileRead, CandidateProfileUpdate
from app.services import profile_service

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=CandidateProfileRead)
async def get_profile(db: AsyncSession = Depends(get_db)) -> CandidateProfileRead:
    profile = await profile_service.get_or_create_profile(db)
    return CandidateProfileRead.model_validate(profile)


@router.put("", response_model=CandidateProfileRead)
async def update_profile(
    payload: CandidateProfileUpdate, db: AsyncSession = Depends(get_db)
) -> CandidateProfileRead:
    profile = await profile_service.update_profile(db, payload)
    return CandidateProfileRead.model_validate(profile)
