"""Business logic for the resume library.

Orchestrates validation, storage, and parsing. Route handlers must not
contain this logic directly - see app/api/routes/resumes.py.
"""
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.repositories import resume_repository
from app.models.resume import ExtractionStatus, Resume
from app.services.resume_parsing import ResumeParsingError, get_parser_for
from app.services.resume_parsing.factory import SUPPORTED_FILE_TYPES
from app.services.storage import StorageBackend

logger = logging.getLogger(__name__)


class ResumeValidationError(Exception):
    """Raised for problems the caller can fix (bad type/size). Maps to a
    4xx response - distinct from ResumeParsingError, which is raised only
    after a file has already passed validation and been accepted."""


class ResumeNotFoundError(Exception):
    pass


@dataclass
class ResumeUpload:
    filename: str
    content: bytes


def _validate_upload(upload: ResumeUpload) -> str:
    if not upload.filename or "." not in upload.filename:
        raise ResumeValidationError("File must have a name with an extension")

    file_type = upload.filename.rsplit(".", 1)[-1].lower()
    if file_type not in SUPPORTED_FILE_TYPES:
        raise ResumeValidationError(
            f"Unsupported file type '.{file_type}'. "
            f"Supported types: {', '.join(sorted(SUPPORTED_FILE_TYPES))}"
        )

    settings = get_settings()
    max_bytes = settings.max_resume_size_mb * 1024 * 1024
    if len(upload.content) == 0:
        raise ResumeValidationError("Uploaded file is empty")
    if len(upload.content) > max_bytes:
        raise ResumeValidationError(
            f"File exceeds the maximum size of {settings.max_resume_size_mb}MB"
        )

    return file_type


async def upload_resume(
    db: AsyncSession,
    storage: StorageBackend,
    upload: ResumeUpload,
    display_name: str | None = None,
) -> Resume:
    file_type = _validate_upload(upload)

    stored_path = storage.save(upload.content, upload.filename)

    try:
        parser = get_parser_for(file_type)
        parsed = parser.parse(upload.content)
        extraction_status = ExtractionStatus.SUCCESS
        extracted_text = parsed.text
        extraction_error = None
    except ResumeParsingError as exc:
        logger.warning("Resume extraction failed for %s: %s", upload.filename, exc)
        extraction_status = ExtractionStatus.FAILED
        extracted_text = None
        extraction_error = str(exc)

    resume = await resume_repository.create_resume(
        db,
        original_filename=upload.filename,
        display_name=display_name or upload.filename,
        file_path=stored_path,
        file_type=file_type,
        file_size=len(upload.content),
        extracted_text=extracted_text,
        extraction_status=extraction_status,
        extraction_error=extraction_error,
    )
    return resume


async def list_resumes(db: AsyncSession) -> list[Resume]:
    return await resume_repository.list_resumes(db)


async def get_resume(db: AsyncSession, resume_id: uuid.UUID) -> Resume:
    resume = await resume_repository.get_resume(db, resume_id)
    if resume is None:
        raise ResumeNotFoundError(f"Resume {resume_id} not found")
    return resume


async def delete_resume(
    db: AsyncSession, storage: StorageBackend, resume_id: uuid.UUID
) -> None:
    resume = await get_resume(db, resume_id)
    await resume_repository.delete_resume(db, resume)
    try:
        storage.delete(resume.file_path)
    except OSError:
        logger.warning("Could not delete resume file for %s", resume_id)
