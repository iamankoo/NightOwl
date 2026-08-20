"""Session-oriented orchestration for the browser automation engine.

Ties together BrowserManager, PageInspector, FormDetector, FieldMapper,
and FormFiller - none of their logic is duplicated here, this module only
sequences calls to them and owns the in-memory session store (no Celery/
Redis; Phase 5 is deliberately kept simple, and every Playwright call
here is async so it never blocks FastAPI's event loop).
"""
import logging
import uuid
from datetime import datetime
from urllib.parse import urlparse

from playwright.async_api import Page
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.services.context_loader import load_candidate_context
from app.browser.exceptions import (
    FinalSubmissionBlockedError,
    FormDetectionError,
    InvalidURLError,
    SessionNotFoundError,
)
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.manager import BrowserManager
from app.browser.models import (
    BrowserSession,
    ButtonRole,
    CheckboxIntent,
    ElementType,
    FilePurpose,
    FormField,
    HumanInterventionEvent,
    PreSubmissionCheckResult,
    SessionStatus,
    SubmissionResult,
)
from app.browser.navigation import find_navigation_button
from app.browser.page_inspector import PageInspector
from app.core.config import Settings
from app.services import resume_service
from app.services.storage import StorageBackend

logger = logging.getLogger(__name__)

_ALLOWED_SCHEMES = {"http", "https"}

_MIME_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

# Both "waiting for a human" statuses in general (WAITING_FOR_HUMAN) and
# the two more specific ones - a session in any of these is paused and
# must never silently flip back to READY without an explicit resume
# check (see resume_after_human).
_PAUSED_STATUSES = frozenset(
    {
        SessionStatus.WAITING_FOR_HUMAN,
        SessionStatus.WAITING_FOR_CAPTCHA,
        SessionStatus.WAITING_FOR_AUTH,
        SessionStatus.WAITING_FOR_EMAIL_VERIFICATION,
    }
)

_CONFIRMATION_TEXT_HINTS = (
    "application submitted",
    "thank you for applying",
    "successfully submitted",
    "application received",
    "we have received your application",
    "your application has been submitted",
    "confirmation number",
    "application id",
    "reference number",
)


def _validate_url(url: str) -> str:
    try:
        parsed = urlparse(url)
    except ValueError as exc:
        raise InvalidURLError(f"Malformed URL: {url!r}") from exc
    if parsed.scheme not in _ALLOWED_SCHEMES or not parsed.netloc:
        raise InvalidURLError(
            f"URL {url!r} must use http:// or https:// - refusing scheme {parsed.scheme!r}"
        )
    return url


class SessionStore:
    """Holds the mutable session state as a standalone singleton (see
    app/api/deps.py::get_session_store), separate from BrowserService
    itself. BrowserService is cheap to reconstruct per-request (so its
    FieldMapper/QuestionAnswerer flow through FastAPI's normal Depends()
    chain, letting app.dependency_overrides reach the Ollama client in
    tests, exactly like every other agents/* dependency in this project)
    - but sessions must survive across separate HTTP requests (open, then
    later inspect/fill/close), so that state lives here instead."""

    def __init__(self) -> None:
        self.sessions: dict[str, BrowserSession] = {}
        # Last analyze_form() snapshot per session, so fill()/advance_page()
        # act on the same fields the caller most recently saw rather than
        # re-inspecting (and potentially seeing a changed DOM) implicitly.
        self.last_fields: dict[str, list[FormField]] = {}


class BrowserService:
    def __init__(
        self,
        manager: BrowserManager,
        inspector: PageInspector,
        detector: FormDetector,
        mapper: FieldMapper,
        filler: FormFiller,
        store: SessionStore,
        settings: Settings,
    ):
        self._manager = manager
        self._inspector = inspector
        self._detector = detector
        self._mapper = mapper
        self._filler = filler
        self._sessions = store.sessions
        self._last_fields = store.last_fields
        self._settings = settings

    def _get_session(self, session_id: str) -> BrowserSession:
        session = self._sessions.get(session_id)
        if session is None or session.status == SessionStatus.CLOSED:
            raise SessionNotFoundError(f"No open browser session {session_id!r}")
        return session

    def get_session_info(self, session_id: str) -> BrowserSession:
        """Looks up a session regardless of status (including CLOSED) -
        used by API routes that need to report the final state of a
        session that was just closed."""
        session = self._sessions.get(session_id)
        if session is None:
            raise SessionNotFoundError(f"No browser session {session_id!r}")
        return session

    def get_page(self, session_id: str) -> Page:
        """Read-only access to a session's live Playwright Page, for
        callers that need to run their own page.evaluate() extraction
        against the SAME already-open page (e.g. JobDescriptionExtractor
        - see app/jobs/job_extractor.py) without this module needing to
        know anything about job-domain concerns. Never creates a second
        browser/page - it's the exact Page this session already owns."""
        session = self._get_session(session_id)
        assert session.page is not None
        return session.page

    async def navigate(self, session_id: str, url: str) -> BrowserSession:
        """Navigates an EXISTING session's page to `url`, in place -
        distinct from open_url() (which always creates a brand new
        session). Used for moving from a job posting page to a
        separately-discovered application URL within the same isolated
        context. Subject to the same http/https-only validation as
        open_url(); re-checks CAPTCHA/auth after navigating, exactly like
        advance_page()."""
        session = self._get_session(session_id)
        validated = _validate_url(url)
        page = session.page
        assert page is not None

        # Reset to a non-paused status BEFORE re-checking blockers below -
        # navigate() can be called on a session that is CURRENTLY paused
        # (e.g. resolving a WAITING_FOR_EMAIL_VERIFICATION prompt by
        # following a verification link - see
        # app/jobs/processor.py::_try_resolve_email_verification).
        # _check_for_blockers() only ever sets a paused status when it
        # positively detects one; it never clears a stale one, so without
        # this reset the post-navigation "not in _PAUSED_STATUSES" check
        # below would still see the OLD paused status even after
        # navigating to a page with no blocker at all.
        session.touch(SessionStatus.NAVIGATING)
        await page.goto(validated, wait_until="domcontentloaded")
        session.current_url = page.url
        session.title = await page.title()
        # DOM has changed - never assume the previous field snapshot is
        # still valid.
        self._last_fields.pop(session_id, None)
        await self._check_for_blockers(session)
        if session.status not in _PAUSED_STATUSES:
            session.touch(SessionStatus.READY)
        return session

    async def open_url(self, url: str, persistent_profile_dir: str | None = None) -> BrowserSession:
        """Opens `url` in a fresh, isolated session. If
        `persistent_profile_dir` is given, uses a dedicated PERSISTENT
        browser context (see BrowserManager.new_persistent_context)
        instead of an ephemeral one - for sites requiring a manual login
        that should survive restarts (e.g. Google/Gmail). That context is
        never closed on close() - only the session's page reference is
        released - so the login persists for the next session."""
        validated = _validate_url(url)
        if persistent_profile_dir:
            context = await self._manager.new_persistent_context(persistent_profile_dir)
            page = context.pages[0] if context.pages else await context.new_page()
        else:
            context, page = await self._manager.new_page()

        session_id = str(uuid.uuid4())
        now = datetime.utcnow()
        session = BrowserSession(
            session_id=session_id,
            status=SessionStatus.NAVIGATING,
            current_url=None,
            title=None,
            created_at=now,
            updated_at=now,
            context=context,
            page=page,
            persistent_profile_dir=persistent_profile_dir,
        )
        self._sessions[session_id] = session
        try:
            await page.goto(validated, wait_until="domcontentloaded")
            session.current_url = page.url
            session.origin_domain = urlparse(page.url).netloc
            session.title = await page.title()
            await self._check_for_blockers(session)
        except Exception:
            # Navigation failed - don't leak the context/session; a caller
            # that catches this exception must not be left with an
            # unusable, never-closeable session in the store.
            session.touch(SessionStatus.FAILED)
            if not persistent_profile_dir:
                await self._manager.close_context(context)
            del self._sessions[session_id]
            raise

        if session.status not in _PAUSED_STATUSES:
            session.touch(SessionStatus.READY)
        logger.info("browser.opened", extra={"session_id": session_id, "url": session.current_url})
        return session

    async def _check_for_blockers(self, session: BrowserSession) -> None:
        page = session.page
        assert page is not None
        text_excerpt = await self._inspector.get_visible_text_excerpt(page)
        if await self._inspector.detect_captcha(page):
            session.intervention_events.append(
                HumanInterventionEvent(reason="CAPTCHA or bot-verification challenge detected.")
            )
            session.touch(SessionStatus.WAITING_FOR_CAPTCHA)
            return
        # Checked BEFORE the generic auth-page check below - both share
        # the "verification code" keyword, and an application asking to
        # check email for a code is more specifically an email-
        # verification case (Phase 6C) than a generic login/MFA page.
        if await self._inspector.detect_email_verification_prompt(page, text_excerpt):
            session.intervention_events.append(
                HumanInterventionEvent(reason="This page is asking to check email for a verification code/link.")
            )
            session.touch(SessionStatus.WAITING_FOR_EMAIL_VERIFICATION)
            return
        if await self._inspector.detect_authentication_page(page, text_excerpt):
            session.intervention_events.append(
                HumanInterventionEvent(reason="This page appears to require authentication (login/OTP/MFA).")
            )
            session.touch(SessionStatus.WAITING_FOR_AUTH)

    async def resume_after_human(self, session_id: str) -> BrowserSession:
        """Re-checks CAPTCHA/authentication state after the user reports
        having completed it manually in the dedicated NightOwl browser
        window. Never trusts that report alone - always re-verifies live
        against the page before resuming; if the challenge is still
        present, the session stays paused with an updated event rather
        than optimistically continuing."""
        session = self._get_session(session_id)
        if session.status not in _PAUSED_STATUSES:
            return session

        page = session.page
        assert page is not None
        still_captcha = await self._inspector.detect_captcha(page)
        text_excerpt = await self._inspector.get_visible_text_excerpt(page)
        still_email_verification = await self._inspector.detect_email_verification_prompt(page, text_excerpt)
        still_auth = await self._inspector.detect_authentication_page(page, text_excerpt)
        session.last_resume_check_passed = not (still_captcha or still_email_verification or still_auth)

        if still_captcha:
            session.intervention_events.append(
                HumanInterventionEvent(reason="CAPTCHA still appears to be active - not resuming yet.")
            )
            session.touch(SessionStatus.WAITING_FOR_CAPTCHA)
        elif still_email_verification:
            # Covers a human manually checking email and entering the
            # code/following the link themselves, then clicking Resume -
            # re-verified live, never trusted just because they said so.
            session.intervention_events.append(
                HumanInterventionEvent(reason="Still waiting on email verification - not resuming yet.")
            )
            session.touch(SessionStatus.WAITING_FOR_EMAIL_VERIFICATION)
        elif still_auth:
            session.intervention_events.append(
                HumanInterventionEvent(reason="Authentication still appears to be required - not resuming yet.")
            )
            session.touch(SessionStatus.WAITING_FOR_AUTH)
        else:
            session.current_url = page.url
            session.title = await page.title()
            session.intervention_events.append(
                HumanInterventionEvent(reason="Human intervention resolved - NightOwl is resuming.")
            )
            session.touch(SessionStatus.READY)
        return session

    async def inspect(self, session_id: str) -> tuple[BrowserSession, str, bool, bool, bool]:
        session = self._get_session(session_id)
        page = session.page
        assert page is not None
        session.touch(SessionStatus.INSPECTING)

        text_excerpt = await self._inspector.get_visible_text_excerpt(page)
        raw_elements = await self._inspector.extract_elements(page)
        fields = self._detector.build_fields(raw_elements, page.url)
        confidence = self._detector.compute_form_confidence(fields, text_excerpt)
        auth = await self._inspector.detect_authentication_page(page, text_excerpt)
        captcha = await self._inspector.detect_captcha(page)

        session.current_url = page.url
        session.title = await page.title()
        if captcha:
            session.intervention_events.append(
                HumanInterventionEvent(reason="CAPTCHA or bot-verification challenge detected.")
            )
            session.touch(SessionStatus.WAITING_FOR_CAPTCHA)
        elif auth:
            session.intervention_events.append(
                HumanInterventionEvent(reason="This page appears to require authentication.")
            )
            session.touch(SessionStatus.WAITING_FOR_AUTH)
        else:
            session.touch(SessionStatus.READY)

        return session, text_excerpt, confidence > 0, auth, captcha

    async def analyze_form(self, session_id: str) -> tuple[BrowserSession, list[FormField], float]:
        session = self._get_session(session_id)
        page = session.page
        assert page is not None
        session.touch(SessionStatus.INSPECTING)

        text_excerpt = await self._inspector.get_visible_text_excerpt(page)
        raw_elements = await self._inspector.extract_elements(page)
        fields = self._detector.build_fields(raw_elements, page.url)
        confidence = self._detector.compute_form_confidence(fields, text_excerpt)

        self._last_fields[session_id] = fields
        session.touch(SessionStatus.READY)
        return session, fields, confidence

    async def fill(
        self,
        db: AsyncSession,
        storage: StorageBackend,
        session_id: str,
        resume_id: uuid.UUID | None,
        job_description: str | None,
    ) -> tuple[BrowserSession, list[FormField], list[FormField]]:
        session = self._get_session(session_id)
        page = session.page
        assert page is not None

        fields = self._last_fields.get(session_id)
        if fields is None:
            _, fields, _ = await self.analyze_form(session_id)

        resume = await resume_service.get_resume(db, resume_id) if resume_id is not None else None
        context = await load_candidate_context(db, resume)

        session.touch(SessionStatus.FILLING)
        mapped_fields = await self._mapper.map_fields(db, fields, context, resume_id, job_description)

        async def resume_provider(resume_id_str: str) -> dict:
            if resume is not None and str(resume.id) == resume_id_str:
                target = resume
            else:
                target = await resume_service.get_resume(db, uuid.UUID(resume_id_str))
            content = storage.read(target.file_path)
            mime = _MIME_TYPES.get(target.file_type, "application/octet-stream")
            return {"name": target.original_filename, "mimeType": mime, "buffer": content}

        filled, skipped = await self._filler.fill_fields(page, mapped_fields, resume_provider)
        self._last_fields[session_id] = mapped_fields

        for field in mapped_fields:
            if field.requires_human_review:
                session.intervention_events.append(
                    HumanInterventionEvent(
                        reason=field.review_reason or "Human review required.",
                        field=field.field_id,
                        question=field.question,
                    )
                )

        session.touch(
            SessionStatus.WAITING_FOR_HUMAN
            if any(f.requires_human_review for f in mapped_fields)
            else SessionStatus.READY
        )
        return session, filled, skipped

    async def advance_page(self, session_id: str) -> BrowserSession:
        session = self._get_session(session_id)
        page = session.page
        assert page is not None

        fields = self._last_fields.get(session_id)
        if not fields:
            _, fields, _ = await self.analyze_form(session_id)

        button = find_navigation_button(fields, ButtonRole.NAVIGATION_NEXT)
        if button is None:
            raise FormDetectionError("No navigation-next button found on the current page.")

        await self._filler.click_navigation_button(page, button)
        await page.wait_for_load_state("domcontentloaded")
        session.current_url = page.url
        session.title = await page.title()
        # DOM has changed (new page) - never assume the previous field
        # snapshot is still valid; force a fresh analyze_form() next time.
        self._last_fields.pop(session_id, None)
        await self._check_for_blockers(session)
        if session.status not in _PAUSED_STATUSES:
            session.touch(SessionStatus.READY)
        return session

    async def enter_verification_code(self, session_id: str, code: str) -> BrowserSession:
        """Phase 6C: fills a code NightOwl already extracted from a
        Gmail verification email (see
        app/gmail/application_verification_service.py) into the current
        page's OTP field and clicks a navigation-style continue button -
        never a FINAL_SUBMISSION button (click_navigation_button
        independently re-verifies that live, exactly as advance_page()
        does). Uses the existing browser session - never opens a new one.
        """
        session = self._get_session(session_id)
        page = session.page
        assert page is not None

        _, fields, _ = await self.analyze_form(session_id)
        otp_field = self._find_otp_field(fields)
        if otp_field is None:
            raise FormDetectionError("No plausible verification-code field found on the current page.")

        await page.fill(otp_field.selector, code)

        button = find_navigation_button(fields, ButtonRole.NAVIGATION_NEXT)
        if button is not None:
            await self._filler.click_navigation_button(page, button)
            await page.wait_for_load_state("domcontentloaded")

        session.current_url = page.url
        session.title = await page.title()
        self._last_fields.pop(session_id, None)
        # See navigate()'s matching comment - _check_for_blockers() never
        # clears a stale paused status on its own, and this method is
        # always called on a session that STARTS WAITING_FOR_EMAIL_VERIFICATION.
        session.touch(SessionStatus.NAVIGATING)
        await self._check_for_blockers(session)
        if session.status not in _PAUSED_STATUSES:
            session.touch(SessionStatus.READY)
        return session

    @staticmethod
    def _find_otp_field(fields: list[FormField]) -> FormField | None:
        text_like = [
            f
            for f in fields
            if f.visible
            and f.enabled
            and f.element_type in (ElementType.TEXT_INPUT, ElementType.NUMBER_INPUT, ElementType.PHONE_INPUT)
        ]
        keywords = ("otp", "code", "verification", "verify")
        for field in text_like:
            haystack = " ".join(
                filter(None, [field.label, field.placeholder, field.aria_label, field.name, field.id])
            ).lower()
            if any(keyword in haystack for keyword in keywords):
                return field
        # A single visible text-like input is the extremely common
        # "enter the code we emailed you" page shape - use it, but never
        # guess among several unlabeled candidates.
        return text_like[0] if len(text_like) == 1 else None

    async def _run_pre_submission_checks(
        self, session_id: str
    ) -> tuple[PreSubmissionCheckResult, FormField | None]:
        """The 11-point AUTO_SUBMIT safety checklist. Every check is
        independent and re-verified live against the current page - none
        of them trust cached FormField state alone where a live re-check
        is possible. `passed` is True only if every single check passes."""
        session = self._get_session(session_id)
        page = session.page
        assert page is not None
        fields = self._last_fields.get(session_id) or []

        checks: dict[str, bool] = {}
        reasons: list[str] = []

        data_fields = [f for f in fields if f.element_type not in (ElementType.BUTTON, ElementType.LINK)]

        required_unresolved = [f for f in data_fields if f.required and not f.filled]
        checks["required_fields_resolved"] = not required_unresolved
        if required_unresolved:
            reasons.append(f"{len(required_unresolved)} required field(s) are not filled.")

        review_pending = [f for f in data_fields if f.requires_human_review]
        checks["no_human_review_pending"] = not review_pending
        if review_pending:
            reasons.append(f"{len(review_pending)} field(s) still require human review.")

        captcha_active = await self._inspector.detect_captcha(page)
        checks["no_captcha_active"] = not captcha_active
        if captcha_active:
            reasons.append("A CAPTCHA challenge is currently active.")

        text_excerpt = await self._inspector.get_visible_text_excerpt(page)
        auth_required = await self._inspector.detect_authentication_page(page, text_excerpt)
        checks["authentication_complete"] = not auth_required
        if auth_required:
            reasons.append("The current page appears to require authentication.")

        resume_fields = [f for f in data_fields if f.file_purpose == FilePurpose.RESUME and f.required]
        checks["resume_upload_ok"] = all(f.filled for f in resume_fields)
        if not checks["resume_upload_ok"]:
            reasons.append("A required resume upload did not succeed.")

        unresolved_consent = [
            f for f in data_fields if f.checkbox_intent == CheckboxIntent.CONSENT_LEGAL and f.required and not f.filled
        ]
        checks["required_declarations_handled"] = not unresolved_consent
        if unresolved_consent:
            reasons.append(f"{len(unresolved_consent)} required legal/consent declaration(s) are unresolved.")

        try:
            invalid_count = await page.evaluate("() => document.querySelectorAll(':invalid').length")
        except Exception:
            invalid_count = 0
        checks["no_validation_errors"] = invalid_count == 0
        if invalid_count:
            reasons.append(f"{invalid_count} field(s) currently fail native browser validation.")

        submit_button = next((f for f in fields if f.button_role == ButtonRole.FINAL_SUBMISSION), None)
        checks["final_button_identified"] = submit_button is not None
        if submit_button is None:
            reasons.append("No final-submission button was positively identified on this page.")

        submit_button_stable = False
        if submit_button is not None:
            try:
                submit_button_stable = await page.is_visible(submit_button.selector) and await page.is_enabled(
                    submit_button.selector
                )
            except Exception:
                submit_button_stable = False
        checks["submit_button_stable"] = submit_button_stable
        if submit_button is not None and not submit_button_stable:
            reasons.append("The final-submission button is not currently visible/enabled.")

        current_domain = urlparse(page.url).netloc
        domain_matches = bool(session.origin_domain) and current_domain == session.origin_domain
        checks["domain_matches_session"] = domain_matches
        if not domain_matches:
            reasons.append(
                f"Current domain {current_domain!r} does not match this session's original "
                f"domain {session.origin_domain!r} - refusing to submit after an unexpected navigation."
            )

        result = PreSubmissionCheckResult(passed=all(checks.values()), checks=checks, failure_reasons=reasons)
        return result, submit_button

    async def _detect_submission_confirmation(self, page: Page, before_url: str) -> tuple[bool, str | None]:
        if page.url != before_url:
            return True, f"url_changed:{page.url}"
        try:
            text = (await self._inspector.get_visible_text_excerpt(page)).lower()
        except Exception:
            text = ""
        for hint in _CONFIRMATION_TEXT_HINTS:
            if hint in text:
                return True, f"text:{hint}"
        try:
            has_confirmation_element = await page.evaluate(
                "() => !!document.querySelector("
                "'[data-testid*=\"confirmation\"], [class*=\"confirmation\"], [id*=\"confirmation\"]')"
            )
        except Exception:
            has_confirmation_element = False
        if has_confirmation_element:
            return True, "confirmation_element"
        return False, None

    async def submit(
        self, session_id: str
    ) -> tuple[BrowserSession, PreSubmissionCheckResult, SubmissionResult | None]:
        """The ONLY entry point that can lead to a real final-submission
        click. AUTO_SUBMIT=false (default) preserves Phase 5's exact
        behavior unconditionally - final submission stays
        FINAL_SUBMISSION_BLOCKED and a human must click it themselves.
        AUTO_SUBMIT=true additionally requires every one of the 11
        pre-submission checks to pass; if even one fails, nothing is
        clicked and the session is routed to human review instead. A
        successful click is followed by a real attempt to detect
        confirmation - a click with no detected confirmation is reported
        as SUBMISSION_UNCONFIRMED, never as a false SUBMITTED."""
        session = self._get_session(session_id)

        if not self._settings.auto_submit:
            session.touch(SessionStatus.WAITING_FOR_HUMAN)
            result = PreSubmissionCheckResult(
                passed=False,
                checks={},
                failure_reasons=[
                    "AUTO_SUBMIT is disabled (default) - final submission remains blocked; "
                    "a human must submit manually."
                ],
            )
            return session, result, None

        check_result, submit_button = await self._run_pre_submission_checks(session_id)
        if not check_result.passed or submit_button is None:
            session.touch(SessionStatus.WAITING_FOR_HUMAN)
            for reason in check_result.failure_reasons:
                session.intervention_events.append(HumanInterventionEvent(reason=reason))
            return session, check_result, None

        page = session.page
        assert page is not None
        before_url = page.url

        session.touch(SessionStatus.READY_TO_SUBMIT)
        session.touch(SessionStatus.SUBMITTING)
        try:
            await self._filler.click_final_submission(page, submit_button)
        except FinalSubmissionBlockedError as exc:
            session.touch(SessionStatus.WAITING_FOR_HUMAN)
            session.intervention_events.append(HumanInterventionEvent(reason=str(exc)))
            result = SubmissionResult(submitted=False, confirmed=False, reason=str(exc))
            session.submission_result = result
            return session, check_result, result

        try:
            await page.wait_for_load_state(
                "domcontentloaded", timeout=self._settings.playwright_navigation_timeout_ms
            )
        except Exception:
            pass
        await page.wait_for_timeout(500)

        confirmed, signal = await self._detect_submission_confirmation(page, before_url)
        session.current_url = page.url
        try:
            session.title = await page.title()
        except Exception:
            pass
        if confirmed:
            session.touch(SessionStatus.SUBMITTED)
            result = SubmissionResult(submitted=True, confirmed=True, confirmation_signal=signal)
            logger.warning(
                "browser.submission_confirmed", extra={"session_id": session_id, "signal": signal}
            )
        else:
            session.touch(SessionStatus.SUBMISSION_UNCONFIRMED)
            session.intervention_events.append(
                HumanInterventionEvent(
                    reason="Submission was clicked but could not be reliably confirmed - please verify manually."
                )
            )
            result = SubmissionResult(submitted=True, confirmed=False, reason="No confirmation signal detected.")
            logger.warning("browser.submission_unconfirmed", extra={"session_id": session_id})

        session.submission_result = result
        return session, check_result, result

    async def close(self, session_id: str) -> None:
        session = self._get_session(session_id)
        if session.context is not None and not session.persistent_profile_dir:
            # Persistent-profile sessions leave their context running (see
            # open_url) so a manual login survives for the next session -
            # only ephemeral, per-job-application contexts are closed here.
            await self._manager.close_context(session.context)
        session.context = None
        session.page = None
        session.touch(SessionStatus.CLOSED)
        self._last_fields.pop(session_id, None)
        logger.info("browser.closed", extra={"session_id": session_id})
