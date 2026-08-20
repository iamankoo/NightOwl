"""Sends an already-drafted, already-approved OutreachEmail through the
existing Gmail integration (Phase 6D spec sections 15/16/18/29). Never
marks an email SENT except after GmailProvider.send_message confirms the
send (section 35); never sends while EMAIL_SEND_ENABLED is false, Gmail
isn't connected/send-authorized, or the draft still requires human review.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.repositories import outreach_email_repository, resume_repository
from app.gmail.connection_service import GmailConnectionService
from app.gmail.dto import GmailAttachment, GmailSendRequest
from app.gmail.exceptions import GmailError
from app.gmail.provider import GmailProvider
from app.models.outreach_email import OutreachEmail, OutreachEmailStatus
from app.outreach.duplicate_detector import find_recent_duplicate
from app.services.storage import StorageBackend

_MIME_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
}

RESUME_ATTACHMENT_UNSUPPORTED = "RESUME_ATTACHMENT_REQUIRES_GMAIL_SEND_SUPPORT"


class OutreachSendError(Exception):
    """A send was refused/failed for a reason the caller should surface
    verbatim to the user - never silently swallowed."""


@dataclass
class SendResult:
    outreach_email: OutreachEmail
    duplicate_warning: str | None = None


class OutreachSendService:
    def __init__(
        self,
        settings: Settings,
        gmail_provider: GmailProvider,
        connection_service: GmailConnectionService,
        storage: StorageBackend,
    ):
        self._settings = settings
        self._gmail_provider = gmail_provider
        self._connection_service = connection_service
        self._storage = storage

    async def send(
        self, db: AsyncSession, outreach_email: OutreachEmail, override_duplicate: bool = False
    ) -> SendResult:
        if not self._settings.email_send_enabled:
            raise OutreachSendError(
                "Sending outreach email is disabled - set EMAIL_SEND_ENABLED=true in .env to enable it."
            )

        if outreach_email.status == OutreachEmailStatus.SENT:
            raise OutreachSendError("This outreach email has already been sent.")
        if outreach_email.status not in (
            OutreachEmailStatus.DRAFT,
            OutreachEmailStatus.READY,
            OutreachEmailStatus.AWAITING_APPROVAL,
            OutreachEmailStatus.FAILED,
        ):
            raise OutreachSendError(f"Cannot send an outreach email in status '{outreach_email.status.value}'.")

        if outreach_email.requires_human_review:
            raise OutreachSendError(
                outreach_email.review_reason or "This draft requires human review before it can be sent."
            )

        duplicate_warning = None
        if not override_duplicate:
            duplicate = await find_recent_duplicate(
                db,
                outreach_email.recipient_email,
                outreach_email.company_name,
                outreach_email.role_title,
                exclude_id=outreach_email.id,
            )
            if duplicate is not None:
                raise OutreachSendError(
                    f"An outreach email was already {duplicate.status.value} to "
                    f"{duplicate.recipient_email} for {duplicate.company_name}"
                    + (f" ({duplicate.role_title})" if duplicate.role_title else "")
                    + " - resend with override_duplicate=true if this is intentional."
                )

        info = await self._connection_service.status(db)
        if not self._connection_service.has_send_scope(info):
            raise OutreachSendError(
                "Gmail is not authorized to send email - grant send permission from the Gmail "
                "dashboard first (a separate consent step from the read-only connection)."
            )

        attachment = None
        if outreach_email.attach_resume:
            if outreach_email.resume_id is None:
                raise OutreachSendError("This draft is set to attach a resume, but no resume was selected.")
            resume = await resume_repository.get_resume(db, outreach_email.resume_id)
            if resume is None:
                raise OutreachSendError("The selected resume could not be found.")
            content = self._storage.read(resume.file_path)
            attachment = GmailAttachment(
                filename=resume.original_filename,
                content=content,
                mime_type=_MIME_TYPES.get(resume.file_type.lower(), "application/octet-stream"),
            )

        outreach_email = await outreach_email_repository.save(
            db, outreach_email, status=OutreachEmailStatus.SENDING, error_message=None
        )

        try:
            result = await self._gmail_provider.send_message(
                GmailSendRequest(
                    to=outreach_email.recipient_email,
                    subject=outreach_email.subject,
                    body_text=outreach_email.body,
                    attachment=attachment,
                )
            )
        except GmailError as exc:
            await outreach_email_repository.save(
                db, outreach_email, status=OutreachEmailStatus.FAILED, error_message=str(exc)
            )
            raise OutreachSendError(str(exc)) from exc

        outreach_email = await outreach_email_repository.save(
            db,
            outreach_email,
            status=OutreachEmailStatus.SENT,
            gmail_message_id=result.message_id,
            gmail_thread_id=result.thread_id,
            sent_at=datetime.utcnow(),
            error_message=None,
        )
        return SendResult(outreach_email=outreach_email, duplicate_warning=duplicate_warning)
