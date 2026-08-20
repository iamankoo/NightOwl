"""Claims and processes exactly one job-queue item at a time, end to end:
open -> extract JD -> analyze -> select resume -> find the application ->
fill -> (submit only if AUTO_SUBMIT) -> record -> mark complete.

Deliberately processes ONE item per call, with no background worker/
queue consumer - the API triggers one processing pass per request (see
POST /api/jobs/queue/process-next). This is intentional (see the Phase
6A spec): it prevents competing browser sessions, excessive ChatGPT
browser usage, duplicate applications, and hard-to-debug interleaving.

Reuses, and never duplicates: BrowserService (the whole Playwright
engine - open/inspect/analyze_form/fill/advance_page/submit),
JobAnalyzer, ResumeMatcher, and QuestionAnswerer (transitively, via
BrowserService.fill()'s job_description parameter - this module never
talks to QuestionAnswerer or ChatGPT directly).
"""
import logging
import uuid
from datetime import datetime
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.job_match import JobMatchResult, Recommendation
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.job_matching_service import JobMatchingService, match_role
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import MIN_CONFIDENT_MATCH_SCORE, MIN_MATCH_MARGIN
from app.browser.browser_service import BrowserService
from app.browser.exceptions import BrowserError, FormDetectionError, SessionNotFoundError
from app.browser.models import BrowserSession, ElementType, SessionStatus
from app.core.config import Settings
from app.db.repositories import application_checkpoint_repository, job_application_repository, job_queue_repository
from app.models.application_checkpoint import CheckpointType
from app.discovery.company_discovery_service import CompanyDiscoveryService
from app.gmail.application_verification_service import (
    ApplicationEmailVerificationService,
)
from app.gmail.relevance import VerificationContext
from app.jobs import events, queue_service
from app.jobs.job_extractor import ExtractedJob, JobDescriptionExtractor
from app.jobs.schemas import QueueItemInput
from app.models.job_application import ApplicationStatus
from app.models.job_queue_item import (
    EmailVerificationStatus,
    JobQueueItem,
    QueueInputType,
    QueueStatus,
)
from app.services import resume_service
from app.services.storage import StorageBackend
from app.whatsapp.notification_service import WhatsAppNotificationService

logger = logging.getLogger(__name__)

# FormDetector.compute_form_confidence's 0-1 scale - above this, the
# current page is treated as the application page itself (an embedded/
# "Easy Apply" form) rather than hunting for a separate Apply link.
APPLICATION_FORM_CONFIDENCE_THRESHOLD = 0.3

# Phase 7D: ordered so a configured minimum can be compared by index.
# HUMAN_REVIEW is deliberately excluded - it is never an eligible
# "proceed automatically" tier, regardless of configuration (see
# _decide_application).
_RECOMMENDATION_TIERS = [
    Recommendation.NOT_RECOMMENDED,
    Recommendation.WEAK_MATCH,
    Recommendation.GOOD_MATCH,
    Recommendation.STRONG_MATCH,
]

_SESSION_STATUS_TO_QUEUE_STATUS = {
    SessionStatus.WAITING_FOR_CAPTCHA: QueueStatus.WAITING_FOR_CAPTCHA,
    SessionStatus.WAITING_FOR_AUTH: QueueStatus.WAITING_FOR_AUTH,
    SessionStatus.WAITING_FOR_HUMAN: QueueStatus.WAITING_FOR_HUMAN,
    SessionStatus.WAITING_FOR_EMAIL_VERIFICATION: QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
}

_QUEUE_STATUS_TO_EVENT = {
    QueueStatus.WAITING_FOR_CAPTCHA: events.CAPTCHA_DETECTED,
    QueueStatus.WAITING_FOR_AUTH: events.AUTH_REQUIRED,
    QueueStatus.WAITING_FOR_HUMAN: events.WAITING_FOR_HUMAN,
    QueueStatus.WAITING_FOR_EMAIL_VERIFICATION: events.EMAIL_VERIFICATION_REQUIRED,
}


class JobProcessingError(Exception):
    """A permanent failure. CAPTCHA/authentication/human-review are
    session STATES, never exceptions - see _Paused below."""


class _Paused(Exception):
    """Internal control-flow signal only - never escapes _process()."""

    def __init__(self, item: JobQueueItem):
        self.item = item


class JobProcessor:
    def __init__(
        self,
        browser_service: BrowserService,
        job_analyzer: JobAnalyzer,
        resume_matcher: ResumeMatcher,
        extractor: JobDescriptionExtractor,
        storage: StorageBackend,
        settings: Settings,
        email_verification_service: ApplicationEmailVerificationService | None = None,
        whatsapp_notification_service: WhatsAppNotificationService | None = None,
        matching_service: JobMatchingService | None = None,
        context_service: CandidateContextService | None = None,
        company_discovery_service: CompanyDiscoveryService | None = None,
    ):
        self._browser = browser_service
        self._job_analyzer = job_analyzer
        self._resume_matcher = resume_matcher
        self._extractor = extractor
        self._storage = storage
        self._settings = settings
        # Phase 7D application-decision gate. None (the default - every
        # pre-Phase-7D caller/test) preserves the exact pre-7D pipeline:
        # no gate runs, resume selection begins immediately after JD
        # analysis, exactly as in Phases 6A-7C. app/api/deps.py's real
        # get_job_processor() supplies both, so the gate IS active for
        # actual application processing - see _decide_application.
        self._matching_service = matching_service
        self._context_service = context_service or CandidateContextService()
        self._job_match_cache: dict[str, JobMatchResult] = {}
        # Phase 7D section 6 - optional (defaults to None, preserving the
        # exact pre-Phase-7D "not implemented, provide a direct URL"
        # behavior for every caller/test that doesn't supply one). Reuses
        # Phase 6B's CompanyDiscoveryService verbatim - never a second
        # discovery engine. See _handle_company_item.
        self._company_discovery_service = company_discovery_service
        # None is a valid, supported configuration (Gmail integration is
        # optional - see app/api/deps.py) - an email-verification pause
        # with no service configured simply stays paused for a human,
        # exactly like before Phase 6C existed.
        self._email_verification_service = email_verification_service
        # Also optional, same reasoning (WhatsApp is off by default - see
        # Phase 6E). A confirmed submission never fails or pauses because
        # of this - see _notify_application_submitted's broad try/except,
        # which is the one deliberate exception to this codebase's
        # otherwise-narrow exception handling: a notification-channel
        # failure must NEVER be allowed to affect application processing
        # (Phase 6E spec section 44).
        self._whatsapp_notification_service = whatsapp_notification_service
        # In-memory only (resets on restart) - avoids repeat JobAnalyzer
        # calls for the same job within one run. Not a persisted,
        # cross-restart cache - see the Phase 6A completion report.
        self._job_analysis_cache: dict[str, JobAnalysis] = {}

    # --- Public entry points ------------------------------------------------

    async def process_next(self, db: AsyncSession) -> JobQueueItem | None:
        item = await job_queue_repository.find_next_pending(db)
        if item is None:
            return None
        return await self._process(db, item)

    async def resume_item(self, db: AsyncSession, item_id: uuid.UUID) -> JobQueueItem:
        item = await job_queue_repository.get(db, item_id)
        if item is None:
            raise JobProcessingError(f"Queue item {item_id} not found")
        if item.status not in (
            QueueStatus.WAITING_FOR_HUMAN,
            QueueStatus.WAITING_FOR_CAPTCHA,
            QueueStatus.WAITING_FOR_AUTH,
        ):
            raise JobProcessingError(
                f"Queue item {item_id} is not paused for human intervention (status={item.status.value})"
            )
        return await self._process(db, item, resuming=True)

    # --- Orchestration --------------------------------------------------------

    async def _process(self, db: AsyncSession, item: JobQueueItem, resuming: bool = False) -> JobQueueItem:
        if item.input_type.value == "company":
            return await self._handle_company_item(db, item)

        # Captured before the PROCESSING status overwrite below, purely so
        # a successful resume past a CAPTCHA pause can be checkpointed as
        # CAPTCHA_RESOLVED specifically (Phase 7E section 13), rather than
        # a generic/unlabeled continuation.
        was_captcha = resuming and item.status == QueueStatus.WAITING_FOR_CAPTCHA

        if item.started_at is None:
            item = await job_queue_repository.save(db, item, started_at=datetime.utcnow())
        item = await job_queue_repository.save(db, item, status=QueueStatus.PROCESSING)
        events.emit(events.JOB_STARTED, item.id, url=item.job_url)

        try:
            if resuming and item.browser_session_id:
                try:
                    session = await self._browser.resume_after_human(item.browser_session_id)
                except SessionNotFoundError:
                    # Phase 7E section 9/27/28: the in-memory browser
                    # session is genuinely gone - a backend restart,
                    # browser crash, or laptop restart since this item was
                    # paused (NightOwl's live Playwright handles never
                    # survive a process restart - see the module docstring
                    # note below). This does NOT mean NightOwl lost the
                    # application's state: the DB row (company/role/
                    # application_url/selected_resume/checkpoints) is
                    # still authoritative. Recover by reopening the
                    # furthest known URL (the actual application page if
                    # already found, never re-guessing) as a NEW session,
                    # rather than failing outright or silently starting
                    # over from the original job posting.
                    target_url = item.application_url or item.job_url
                    session = await self._browser.open_url(target_url)
                    events.emit(events.JOB_PAGE_OPENED, item.id, url=session.current_url)
                    await self._checkpoint(
                        db, item.id, CheckpointType.SESSION_RECOVERED,
                        f"Previous browser session was no longer available - reopened {target_url}.",
                    )
            else:
                target_url = item.application_url or item.job_url
                session = await self._browser.open_url(target_url)
                events.emit(events.JOB_PAGE_OPENED, item.id, url=session.current_url)
                if item.browser_session_id is None:
                    await self._checkpoint(db, item.id, CheckpointType.APPLICATION_OPENED, target_url)
            item = await job_queue_repository.save(db, item, browser_session_id=session.session_id)

            item = await self._raise_if_paused(db, item, session)
            if was_captcha:
                # Got here without _raise_if_paused re-raising _Paused for
                # CAPTCHA - the challenge is confirmed gone (re-verified
                # live against the page, never just trusted - see
                # BrowserService.resume_after_human). Continue
                # automatically from here, in the SAME session - never
                # restart, never refill from scratch (Phase 7E section 13).
                await self._checkpoint(db, item.id, CheckpointType.CAPTCHA_RESOLVED)

            if not item.job_description:
                item = await self._extract_and_analyze(db, item, session)

            job_analysis = self._job_analysis_cache.get(item.normalized_url or item.job_url)

            if item.selected_resume_id is None:
                item = await self._decide_application(db, item, job_analysis)
                item = await self._select_resume(db, item, job_analysis)

            if item.application_url is None:
                item, session = await self._find_application(db, item, session)
                item = await self._raise_if_paused(db, item, session)

            item = await self._apply(db, item, session)

            if self._settings.auto_submit:
                item = await self._submit(db, item, session)
            events.emit(events.JOB_COMPLETED, item.id, status=item.status.value)
            return item
        except _Paused as paused:
            return paused.item
        except BrowserError as exc:
            return await self._fail(db, item, str(exc))
        except JobProcessingError as exc:
            return await self._fail(db, item, str(exc))

    async def _raise_if_paused(
        self, db: AsyncSession, item: JobQueueItem, session: BrowserSession
    ) -> JobQueueItem:
        if session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION:
            item = await self._try_resolve_email_verification(db, item, session)
            # Resolution mutates `session` in place (same object held by
            # BrowserService's session store) - re-read its status below
            # rather than assuming success.

        queue_status = _SESSION_STATUS_TO_QUEUE_STATUS.get(session.status)
        if queue_status is not None:
            item = await self._pause(db, item, queue_status)
            raise _Paused(item)
        return item

    async def _try_resolve_email_verification(
        self, db: AsyncSession, item: JobQueueItem, session: BrowserSession
    ) -> JobQueueItem:
        """Attempts automated Gmail-based resolution of a
        WAITING_FOR_EMAIL_VERIFICATION pause before ever falling back to
        human review - see the Phase 6C spec's JobProcessor-integration
        flow. Leaves `session.status` as WAITING_FOR_EMAIL_VERIFICATION
        (so the normal pause path in _raise_if_paused takes over) unless
        resolution genuinely succeeds, in which case it advances
        `session.status` to READY (or whatever _check_for_blockers finds
        next) so processing continues in the SAME browser session.
        """
        if self._email_verification_service is None:
            return await self._pause(
                db,
                item,
                QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
                reason="This application requires email verification, but Gmail is not configured. "
                "Check your email and continue manually, or connect Gmail from the dashboard.",
            )

        application_domain = urlparse(item.application_url or item.job_url or "").netloc
        context = VerificationContext(
            company_name=item.company_name, role_title=item.role_title, application_domain=application_domain
        )
        events.emit(events.EMAIL_VERIFICATION_REQUIRED, item.id, company=item.company_name)
        await self._checkpoint(db, item.id, CheckpointType.EMAIL_VERIFICATION_STARTED)

        result = await self._email_verification_service.verify(
            context, already_processed_message_id=item.email_verification_message_id
        )
        item = await job_queue_repository.save(
            db,
            item,
            email_verification_status=result.status,
            email_verification_message_id=result.message_id or item.email_verification_message_id,
        )

        if result.status == EmailVerificationStatus.EMAIL_OTP_REQUIRED and result.otp:
            try:
                await self._browser.enter_verification_code(session.session_id, result.otp)
            except FormDetectionError as exc:
                return await self._pause(
                    db,
                    item,
                    QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
                    reason=f"Found the verification code but could not locate the field to enter it: {exc}",
                )
        elif result.status == EmailVerificationStatus.EMAIL_LINK_REQUIRED and result.verification_link:
            await self._browser.navigate(session.session_id, result.verification_link)
        else:
            return await self._pause(
                db,
                item,
                QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
                reason=result.reason or "Email verification could not be completed automatically.",
            )

        if session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION:
            # The re-check inside enter_verification_code/navigate still
            # sees the prompt (e.g. a wrong/stale code) - never claim
            # success just because NightOwl tried something.
            return await self._pause(
                db,
                item,
                QueueStatus.WAITING_FOR_EMAIL_VERIFICATION,
                reason="Entered a verification code/link, but the page still appears to be waiting on email verification.",
            )

        item = await job_queue_repository.save(
            db, item, email_verification_status=EmailVerificationStatus.EMAIL_VERIFICATION_COMPLETED
        )
        events.emit(events.EMAIL_VERIFICATION_RESOLVED, item.id)
        await self._checkpoint(db, item.id, CheckpointType.EMAIL_VERIFICATION_COMPLETED)
        return item

    # --- Steps ------------------------------------------------------------

    async def _handle_company_item(self, db: AsyncSession, item: JobQueueItem) -> JobQueueItem:
        """Phase 7D sections 6-7: a bare company name now attempts real
        discovery via the EXISTING, unmodified CompanyDiscoveryService
        (Phase 6B - verified official domain, verified careers page,
        listed jobs) rather than immediately giving up. It then looks for
        a discovered job whose title signals ONE of the candidate's
        preferred roles (reusing job_matching_service's role-signal
        matching - never a second role-matching implementation). Only a
        single, unambiguous match is auto-queued (through the exact same
        queue_service.add_item dedup/normalization path the manual
        "Add Jobs" flow uses) - zero or multiple matches fall back to the
        original COMPANY_DISCOVERY_REQUIRED pause, exactly as before,
        just with a more specific reason. This item is never itself
        force-processed into an application - the newly queued URL item
        goes through the full pipeline (including the Phase 7D match
        gate) on its own next processing pass.
        """
        events.emit(events.JOB_STARTED, item.id, company=item.input_value)
        # Captured now, before any further commit (queue_service.add_item
        # and job_queue_repository.save below both commit internally,
        # which expires every loaded object's attributes by default -
        # see the identical note on _apply/_submit above).
        original_started_at = item.started_at

        if self._company_discovery_service is not None:
            try:
                result = await self._company_discovery_service.discover(db, item.input_value)
            except Exception as exc:  # noqa: BLE001 - discovery failure must fall back, never crash the item
                logger.warning("company_discovery.failed", extra={"company": item.input_value, "error": str(exc)})
                result = None

            if result is not None and not result.requires_human_review and result.discovered_jobs:
                context = await self._context_service.build_context(db)
                preferred_roles = list(context.profile.preferred_roles or [])
                matches = [
                    job
                    for job in result.discovered_jobs
                    if match_role(
                        JobAnalysis(job_title=job.title, raw_description=job.title),
                        preferred_roles,
                    ).status.value
                    == "match"
                ]
                if len(matches) == 1:
                    match = matches[0]
                    target_url = match.application_url or match.job_url
                    await queue_service.add_item(db, QueueItemInput(type=QueueInputType.URL, value=target_url))
                    item = await job_queue_repository.save(
                        db,
                        item,
                        status=QueueStatus.SKIPPED,
                        company_name=result.company_name,
                        role_title=match.title,
                        human_review_reason=(
                            f"Discovered and queued a matching role from {result.company_name}'s careers "
                            f"page: '{match.title}' ({target_url}). This company item is superseded by that "
                            "new queue entry."
                        ),
                        started_at=original_started_at or datetime.utcnow(),
                        completed_at=datetime.utcnow(),
                    )
                    events.emit(
                        events.APPLICATION_FOUND, item.id, application_url=target_url, mode="company_discovery"
                    )
                    return item

                if len(matches) > 1:
                    reason = (
                        f"Found {len(matches)} roles at {result.company_name} matching the candidate's "
                        "preferred roles - too ambiguous to pick automatically. Review the Company "
                        "Discovery results and add the specific job to the queue."
                    )
                elif result.discovered_jobs:
                    reason = (
                        f"Found {len(result.discovered_jobs)} open role(s) at {result.company_name}, but none "
                        "signal one of the candidate's preferred roles. Review the Company Discovery results "
                        "and add the specific job to the queue if one is still relevant."
                    )
                else:
                    reason = f"No open roles were found on {result.company_name}'s careers page."
            elif result is not None and result.requires_human_review:
                reason = result.review_reason or (
                    f"Could not confidently verify {item.input_value}'s official company identity/careers page."
                )
            else:
                reason = (
                    "Company/career-page discovery could not be completed automatically for "
                    f"{item.input_value} - use the Company Discovery panel, or provide a direct job URL."
                )
        else:
            reason = (
                "Provide a direct job URL for this company to process it, or use the Company Discovery "
                "panel to search and add a specific job to the queue."
            )

        item = await job_queue_repository.save(
            db,
            item,
            status=QueueStatus.COMPANY_DISCOVERY_REQUIRED,
            company_name=item.input_value,
            human_review_reason=reason,
            started_at=original_started_at or datetime.utcnow(),
            completed_at=datetime.utcnow(),
        )
        return item

    async def _pause(
        self, db: AsyncSession, item: JobQueueItem, status: QueueStatus, reason: str | None = None
    ) -> JobQueueItem:
        fields: dict = {"status": status}
        if reason:
            fields["human_review_reason"] = reason
        event = _QUEUE_STATUS_TO_EVENT.get(status, events.WAITING_FOR_HUMAN)
        events.emit(event, item.id, reason=reason)

        if status == QueueStatus.WAITING_FOR_CAPTCHA:
            # Captured as plain values NOW, before anything below commits -
            # never pass the live `item` object itself into the
            # checkpoint/notification calls, both of which commit
            # internally. SQLAlchemy's expire_on_commit expires EVERY
            # object tracked by the session on ANY commit (not just rows a
            # given commit actually touched), so `item` would otherwise be
            # left expired by these commits - see notify_captcha_required's
            # docstring. job_queue_repository.save() (which both re-saves
            # `item`'s new status AND refreshes it) deliberately runs LAST
            # in this method, specifically so the object this method
            # returns is always guaranteed fresh, no matter what committed
            # above it.
            item_id = item.id
            company_name = item.company_name
            role_title = item.role_title
            application_url = item.application_url or item.job_url

            # Phase 7E sections 11-12: detect + checkpoint + notify -
            # never solve/bypass the challenge itself. Duplicate-safe (see
            # WhatsAppNotificationService.notify_captcha_required) - a
            # second detection for the SAME queue item never re-sends.
            await self._checkpoint(db, item_id, CheckpointType.CAPTCHA_DETECTED, reason)
            if self._whatsapp_notification_service is not None:
                try:
                    await self._whatsapp_notification_service.notify_captcha_required(
                        db, item_id, company_name, role_title, application_url
                    )
                except Exception:  # noqa: BLE001 - a notification failure must never affect processing (Phase 6E section 44)
                    logger.exception("whatsapp_notification.captcha_alert_failed", extra={"queue_item_id": str(item_id)})

        item = await job_queue_repository.save(db, item, **fields)
        return item

    async def _fail(self, db: AsyncSession, item: JobQueueItem, message: str) -> JobQueueItem:
        events.emit(events.JOB_FAILED, item.id, error=message)
        item = await job_queue_repository.save(
            db, item, status=QueueStatus.FAILED, error_message=message, completed_at=datetime.utcnow()
        )
        await self._checkpoint(db, item.id, CheckpointType.FAILED, message[:500])
        return item

    async def _checkpoint(
        self, db: AsyncSession, queue_item_id: uuid.UUID, checkpoint_type: CheckpointType, detail: str | None = None
    ) -> None:
        """Phase 7E: an append-only audit trail of meaningful boundaries
        (see app/models/application_checkpoint.py). Never persists
        anything sensitive - `detail` is always a short, human-readable
        label, never a password/token/OTP/CAPTCHA image. A checkpoint
        write failure must never break processing - it's observability,
        not a control-flow dependency."""
        try:
            await application_checkpoint_repository.create(db, queue_item_id, checkpoint_type, detail)
        except Exception:  # noqa: BLE001
            logger.exception("checkpoint.write_failed", extra={"queue_item_id": str(queue_item_id), "type": checkpoint_type.value})

    async def _extract_and_analyze(
        self, db: AsyncSession, item: JobQueueItem, session: BrowserSession
    ) -> JobQueueItem:
        page = self._browser.get_page(session.session_id)
        extracted: ExtractedJob = await self._extractor.extract(page)
        events.emit(events.JD_EXTRACTED, item.id, source=extracted.source)

        description = extracted.description or ""
        item = await job_queue_repository.save(
            db,
            item,
            company_name=extracted.company,
            role_title=extracted.role_title,
            job_description=description or None,
            source=extracted.source,
        )

        if not item.company_name or not item.role_title or not description.strip():
            item = await self._pause(
                db,
                item,
                QueueStatus.WAITING_FOR_HUMAN,
                reason="Could not reliably determine the company, role, and/or description from this page.",
            )
            raise _Paused(item)

        cache_key = item.normalized_url or item.job_url
        job_analysis = self._job_analysis_cache.get(cache_key)
        if job_analysis is None:
            job_analysis = await self._job_analyzer.analyze(description)
            self._job_analysis_cache[cache_key] = job_analysis
        events.emit(events.JOB_ANALYZED, item.id)
        await self._checkpoint(db, item.id, CheckpointType.JOB_ANALYZED, f"{item.company_name} - {item.role_title}")
        return item

    async def _decide_application(
        self, db: AsyncSession, item: JobQueueItem, job_analysis: JobAnalysis | None
    ) -> JobQueueItem:
        """Phase 7D application-decision gate - consumes the Phase 7C
        JobMatchResult and BLOCKS automatic progression for anything below
        the configured minimum recommendation tier. Never bypasses
        JobMatchingService; never invented/duplicated scoring logic here.

        A NOT_RECOMMENDED job, a known mandatory-knockout FAILURE, or a
        HUMAN_REVIEW recommendation (ambiguous resume, unresolved
        availability, unknown mandatory requirement, ...) all pause the
        SAME way every other "can't safely proceed automatically"
        condition in this module already does - WAITING_FOR_HUMAN, with
        an explanatory reason. This is not a routine "approve this
        application?" confirmation gate for a good match (which would
        violate the Phase 7D "no confirmation dialog in the normal path"
        requirement) - it only ever stops jobs this system has concluded,
        on real evidence, are a poor or unverifiable fit. A STRONG_MATCH/
        GOOD_MATCH-tier job (the configured default) proceeds with no
        pause at all.

        A None matching_service (every pre-Phase-7D caller) makes this a
        no-op, preserving the exact pre-7D pipeline.
        """
        if self._matching_service is None:
            return item

        if job_analysis is None:
            job_analysis = await self._job_analyzer.analyze(item.job_description or "")

        cache_key = item.normalized_url or item.job_url
        match_result = self._job_match_cache.get(cache_key)
        if match_result is None:
            context = await self._context_service.build_context(db)
            resumes = await resume_service.list_resumes(db)
            match_result = await self._matching_service.match(
                db, job_analysis, context, resumes, job_id=item.id
            )
            self._job_match_cache[cache_key] = match_result

        events.emit(
            events.JOB_MATCHED, item.id,
            recommendation=match_result.recommendation.value, score=match_result.overall_score,
        )
        await self._checkpoint(
            db, item.id, CheckpointType.MATCHED,
            f"{match_result.recommendation.value} (score {match_result.overall_score:.1f})",
        )

        minimum = Recommendation(self._settings.auto_apply_minimum_recommendation)
        recommendation = match_result.recommendation

        if recommendation == Recommendation.HUMAN_REVIEW or recommendation not in _RECOMMENDATION_TIERS:
            eligible = False
        else:
            eligible = _RECOMMENDATION_TIERS.index(recommendation) >= _RECOMMENDATION_TIERS.index(minimum)

        if not eligible:
            top_reasons = "; ".join(match_result.reasons[:3])
            reason = (
                f"Job match recommendation is '{recommendation.value}' (score {match_result.overall_score:.1f}), "
                f"below the configured minimum ('{minimum.value}') for automatic application. {top_reasons}"
            )
            item = await self._pause(db, item, QueueStatus.WAITING_FOR_HUMAN, reason=reason)
            raise _Paused(item)

        return item

    async def _select_resume(
        self, db: AsyncSession, item: JobQueueItem, job_analysis: JobAnalysis | None
    ) -> JobQueueItem:
        if job_analysis is None:
            # Defensive - _extract_and_analyze always populates the cache
            # before this runs in the normal flow.
            job_analysis = await self._job_analyzer.analyze(item.job_description or "")

        resumes = await resume_service.list_resumes(db)
        result = await self._resume_matcher.match_all(job_analysis, resumes)

        if not result.results or result.results[0].overall_score < MIN_CONFIDENT_MATCH_SCORE:
            item = await self._pause(
                db,
                item,
                QueueStatus.WAITING_FOR_HUMAN,
                reason="No resume in the library has sufficient match confidence for this role.",
            )
            raise _Paused(item)

        best = result.results[0]
        if len(result.results) > 1:
            second = result.results[1]
            if (best.overall_score - second.overall_score) < MIN_MATCH_MARGIN:
                item = await self._pause(
                    db,
                    item,
                    QueueStatus.WAITING_FOR_HUMAN,
                    reason=(
                        f"Multiple resumes are close matches ({best.resume_name}: "
                        f"{best.overall_score:.1f}, {second.resume_name}: {second.overall_score:.1f}) - "
                        "please choose one from the dashboard."
                    ),
                )
                raise _Paused(item)

        item = await job_queue_repository.save(
            db,
            item,
            selected_resume_id=best.resume_id,
            match_score=best.overall_score,
            match_reasoning=best.reasoning,
            status=QueueStatus.READY_TO_APPLY,
        )
        events.emit(events.RESUME_SELECTED, item.id, resume_id=str(best.resume_id), score=best.overall_score)
        await self._checkpoint(
            db, item.id, CheckpointType.RESUME_SELECTED, f"{best.resume_name} (score {best.overall_score:.1f})"
        )
        return item

    async def _find_application(
        self, db: AsyncSession, item: JobQueueItem, session: BrowserSession
    ) -> tuple[JobQueueItem, BrowserSession]:
        _, fields, confidence = await self._browser.analyze_form(session.session_id)

        if confidence >= APPLICATION_FORM_CONFIDENCE_THRESHOLD:
            item = await job_queue_repository.save(db, item, application_url=session.current_url)
            events.emit(events.APPLICATION_FOUND, item.id, application_url=session.current_url, mode="embedded")
            await self._checkpoint(db, item.id, CheckpointType.APPLICATION_FOUND, session.current_url)
            return item, session

        page = self._browser.get_page(session.session_id)
        extracted = await self._extractor.extract(page)
        candidates = extracted.application_url_candidates

        if not candidates:
            item = await self._pause(
                db, item, QueueStatus.WAITING_FOR_HUMAN, reason="No application link was found on the job page."
            )
            raise _Paused(item)

        target_url = candidates[0].href
        session = await self._browser.navigate(session.session_id, target_url)
        item = await job_queue_repository.save(db, item, browser_session_id=session.session_id)

        if session.status in _SESSION_STATUS_TO_QUEUE_STATUS:
            # Let the single _raise_if_paused() call in _process() persist
            # the pause and raise - avoids pausing/emitting the event twice.
            return item, session

        item = await job_queue_repository.save(db, item, application_url=session.current_url)
        events.emit(events.APPLICATION_FOUND, item.id, application_url=session.current_url, mode="linked")
        await self._checkpoint(db, item.id, CheckpointType.APPLICATION_FOUND, session.current_url)
        return item, session

    async def _apply(self, db: AsyncSession, item: JobQueueItem, session: BrowserSession) -> JobQueueItem:
        item = await job_queue_repository.save(db, item, status=QueueStatus.APPLYING)
        events.emit(events.APPLICATION_STARTED, item.id)
        events.emit(events.FORM_FILLING, item.id)
        await self._checkpoint(db, item.id, CheckpointType.FORM_FILLING_STARTED)

        updated_session, filled, skipped = await self._browser.fill(
            db, self._storage, session.session_id, item.selected_resume_id, item.job_description
        )
        session.status = updated_session.status

        if session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION:
            item = await self._try_resolve_email_verification(db, item, session)

        if session.status == SessionStatus.WAITING_FOR_HUMAN:
            # BrowserService.fill() sets this status specifically because
            # one or more fields need human review (see its
            # `any(f.requires_human_review for f in mapped_fields)` check)
            # - handled here, BEFORE the generic _SESSION_STATUS_TO_QUEUE_STATUS
            # branch below, so the detailed per-field reason is actually
            # used rather than silently discarded. Previously this state
            # fell through to that branch's reason-less _pause() call, and
            # the per-field reason-building below was unreachable dead
            # code - the item paused with human_review_reason=None even
            # though every field's own review_reason was known.
            review_pending = [
                f for f in skipped if f.requires_human_review and f.element_type != ElementType.BUTTON
            ]
            reason = (
                f"{len(review_pending)} field(s) need review: "
                + "; ".join(f"{f.label or f.name or f.field_id}: {f.review_reason}" for f in review_pending[:5])
                if review_pending
                else None
            )
            item = await self._pause(db, item, QueueStatus.WAITING_FOR_HUMAN, reason=reason)
            raise _Paused(item)

        if session.status in _SESSION_STATUS_TO_QUEUE_STATUS:
            item = await self._pause(db, item, _SESSION_STATUS_TO_QUEUE_STATUS[session.status])
            raise _Paused(item)

        # Note the values needed for the application record now, before
        # any further commit - SQLAlchemy's AsyncSession expires every
        # loaded object's attributes after EVERY commit() by default
        # (expire_on_commit=True), so `item`'s attributes are only safe
        # to read synchronously up until the next commit. The item's own
        # status save is deliberately done LAST in this method (below),
        # so the `item` this method returns is the freshly-refreshed one
        # a caller can keep reading without triggering an implicit,
        # unawaited lazy-reload (which fails with MissingGreenlet after
        # the long real-time gap of a Playwright/browser operation).
        resume_id = item.selected_resume_id
        app_fields = dict(
            queue_item_id=item.id,
            company_name=item.company_name,
            role_title=item.role_title,
            job_url=item.job_url,
            application_url=item.application_url,
            resume_id=resume_id,
            status=ApplicationStatus.READY_TO_SUBMIT,
        )
        resume = await resume_service.get_resume(db, resume_id) if resume_id else None
        app_fields["resume_name"] = resume.display_name if resume else None
        existing = await job_application_repository.get_by_queue_item(db, item.id)
        if existing is None:
            await job_application_repository.create(db, **app_fields)
        else:
            await job_application_repository.save(db, existing, **app_fields)

        item = await job_queue_repository.save(db, item, status=QueueStatus.READY_TO_SUBMIT)
        events.emit(events.READY_TO_SUBMIT, item.id, filled_count=len(filled))
        await self._checkpoint(db, item.id, CheckpointType.READY_TO_SUBMIT, f"{len(filled)} field(s) filled")
        return item

    async def _submit(self, db: AsyncSession, item: JobQueueItem, session: BrowserSession) -> JobQueueItem:
        item = await job_queue_repository.save(db, item, status=QueueStatus.SUBMITTING)
        events.emit(events.SUBMISSION_STARTED, item.id)
        await self._checkpoint(db, item.id, CheckpointType.SUBMISSION_STARTED)

        _, check_result, submission_result = await self._browser.submit(session.session_id)
        application = await job_application_repository.get_by_queue_item(db, item.id)
        item_id = item.id  # captured now - see the ordering note below

        # The JobQueueItem's own status save is deliberately done LAST in
        # every branch below (after the JobApplication save, if any) - see
        # the matching note in _apply(): AsyncSession expires every loaded
        # object after each commit() by default, so `item` must be the
        # last thing saved to be safely readable by the caller afterward
        # without an implicit (and here, unsafe/unawaited) lazy-reload.
        if not check_result.passed or submission_result is None:
            reason = "; ".join(check_result.failure_reasons) or "Pre-submission checks did not pass."
            if application is not None:
                await job_application_repository.save(
                    db, application, status=ApplicationStatus.READY_TO_SUBMIT, error_message=reason
                )
            item = await self._pause(db, item, QueueStatus.WAITING_FOR_HUMAN, reason=reason)
            raise _Paused(item)

        if submission_result.confirmed:
            # Read BEFORE any commit below - see the expire_on_commit note
            # above _submit's docstring-comment: every loaded object
            # (including `item`) is expired by the very next commit, so
            # anything needed from `item` must be captured as a plain
            # value now, not re-read from `item` later.
            cache_key = item.normalized_url or item.job_url
            job_analysis = self._job_analysis_cache.get(cache_key)
            opportunity_type = job_analysis.employment_type if job_analysis else None
            job_location = job_analysis.location if job_analysis else None

            if application is not None:
                application = await job_application_repository.save(
                    db,
                    application,
                    status=ApplicationStatus.SUBMITTED,
                    submitted_at=datetime.utcnow(),
                    submission_confirmed=True,
                    confirmation_text=submission_result.confirmation_signal,
                    confirmation_url=self._browser.get_session_info(session.session_id).current_url,
                )
                # `application` was just refreshed by the save() above, so
                # it's safe to read here - but NOT after the item save
                # below, which would expire it again. See
                # _notify_application_submitted's docstring for why this
                # call happens here rather than after emitting the event.
                await self._notify_application_submitted(db, application, opportunity_type, job_location)

            item = await job_queue_repository.save(
                db, item, status=QueueStatus.SUBMITTED, completed_at=datetime.utcnow()
            )
            events.emit(events.SUBMISSION_CONFIRMED, item_id, signal=submission_result.confirmation_signal)
            await self._checkpoint(db, item_id, CheckpointType.SUBMITTED, submission_result.confirmation_signal)
        else:
            if application is not None:
                await job_application_repository.save(
                    db,
                    application,
                    status=ApplicationStatus.SUBMISSION_UNCONFIRMED,
                    submitted_at=datetime.utcnow(),
                    submission_confirmed=False,
                    error_message=submission_result.reason,
                )
            item = await job_queue_repository.save(db, item, status=QueueStatus.SUBMISSION_UNCONFIRMED)
            events.emit(events.SUBMISSION_UNCONFIRMED, item_id)
        return item

    async def _notify_application_submitted(
        self, db: AsyncSession, application, opportunity_type: str | None, location: str | None
    ) -> None:
        """Fires the (optional) WhatsApp application-submitted
        notification. This is the ONLY thing JobProcessor does for
        notifications - message construction, duplicate protection, and
        actually sending all live in WhatsAppNotificationService (Phase
        6E spec section 21/22). Only ever called once, right after the
        SAME confirmed-submission branch that is the sole source of truth
        for "application succeeded" (ApplicationStatus.SUBMITTED with
        submission_confirmed=True) - never a second, independent
        definition of success. `application` must still be freshly
        readable (not expired by a later commit) when this is called -
        see the call site in _submit().

        Deliberately the one place in this module with a broad
        `except Exception` - a WhatsApp/notification failure must never
        propagate into JobProcessor and turn an already-successful,
        already-recorded application into a processing failure (Phase 6E
        spec section 44, "No application impact").
        """
        if self._whatsapp_notification_service is None:
            return
        # Captured BEFORE calling the notification service - it commits
        # internally (creating/updating the ApplicationNotification row),
        # which expires `application`'s attributes (SQLAlchemy's default
        # expire_on_commit). If send_message then raises something the
        # service doesn't itself catch (a non-WhatsAppError), the except
        # block below would otherwise try to read the now-expired
        # `application.id` and fail with MissingGreenlet - masking the
        # original error with an unrelated crash.
        application_id = application.id
        try:
            await self._whatsapp_notification_service.notify_application_submitted(
                db, application, opportunity_type=opportunity_type, location=location
            )
        except Exception:  # noqa: BLE001 - see docstring above
            logger.exception("whatsapp_notification.failed", extra={"job_application_id": str(application_id)})
