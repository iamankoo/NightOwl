"""Resume library HTTP routes. No storage, parsing, or persistence logic
lives here - see app/services/resume_service.py."""
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_storage
from app.db.session import get_db
from app.schemas.resume import ResumeDetail, ResumeSummary
from app.services import resume_service
from app.services.resume_service import (
    ResumeNotFoundError,
    ResumeUpload,
    ResumeValidationError,
)
from app.services.storage import StorageBackend

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", response_model=ResumeDetail, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    display_name: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> ResumeDetail:
    content = await file.read()

    try:
        resume = await resume_service.upload_resume(
            db,
            storage,
            ResumeUpload(filename=file.filename or "", content=content),
            display_name=display_name,
        )
    except ResumeValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return ResumeDetail.model_validate(resume)


@router.get("", response_model=list[ResumeSummary])
async def list_resumes(db: AsyncSession = Depends(get_db)) -> list[ResumeSummary]:
    resumes = await resume_service.list_resumes(db)
    return [ResumeSummary.model_validate(r) for r in resumes]


@router.get("/{resume_id}", response_model=ResumeDetail)
async def get_resume(
    resume_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> ResumeDetail:
    try:
        resume = await resume_service.get_resume(db, resume_id)
    except ResumeNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found"
        )
    return ResumeDetail.model_validate(resume)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> None:
    try:
        await resume_service.delete_resume(db, storage, resume_id)
    except ResumeNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found"
        )
