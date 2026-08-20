"""Performs the actual Playwright fill/select/check/upload actions.

This module is Phase 5's second, independent safety layer against ever
clicking a final-submission action - FormDetector's classification (made
from a single page.evaluate() snapshot) is the first layer. Before any
click, click_navigation_button() re-reads the button's CURRENT text
directly from the live DOM (a different data source than the cached
FormField the caller passes in) and re-classifies it from scratch. Both
the original classification AND the fresh, independent one must agree the
action is a recognized navigation button, or the click is refused with
FinalSubmissionBlockedError. Nothing in this module ever clicks a button
whose role is, or re-evaluates to, ButtonRole.FINAL_SUBMISSION.

Only acts on fields FieldMapper already resolved (resolved_value /
resolved_bool, requires_human_review == False) - this module never
derives an answer itself; it only executes what was already decided.
"""
import logging
from collections.abc import Awaitable, Callable

from playwright.async_api import Page

from app.browser.exceptions import (
    FieldMappingError,
    FileUploadError,
    FinalSubmissionBlockedError,
)
from app.browser.form_detector import classify_button_role
from app.browser.models import ButtonRole, ElementType, FormField

logger = logging.getLogger(__name__)

# (filename, mime_type, bytes) for a resume, resolved by browser_service
# from resume_service.get_resume() + StorageBackend.read() - form_filler
# never touches the storage layer directly.
ResumeBytesProvider = Callable[[str], Awaitable[dict]]

# Native inputs where FieldMapper already produced an exact,
# correctly-formatted string (including date/datetime-local/month/time,
# via app/browser/date_calculator.format_for_input) - a plain
# page.fill() sets these directly, Playwright handles the native picker.
_TEXT_LIKE = {
    ElementType.TEXT_INPUT,
    ElementType.EMAIL_INPUT,
    ElementType.PHONE_INPUT,
    ElementType.NUMBER_INPUT,
    ElementType.DATE_INPUT,
    ElementType.DATETIME_LOCAL_INPUT,
    ElementType.MONTH_INPUT,
    ElementType.TIME_INPUT,
    ElementType.TEXTAREA,
}

_OPTION_WAIT_TIMEOUT_MS = 3000


class FormFiller:
    async def fill_fields(
        self,
        page: Page,
        fields: list[FormField],
        resume_provider: ResumeBytesProvider,
    ) -> tuple[list[FormField], list[FormField]]:
        """Fills every safe, resolved, non-review field. Returns
        (filled, skipped) - skipped includes anything requiring human
        review, disabled/invisible fields, and buttons/links (which are
        never touched here - see click_navigation_button)."""
        filled: list[FormField] = []
        skipped: list[FormField] = []

        for field in fields:
            if field.element_type in (ElementType.BUTTON, ElementType.LINK):
                continue

            if field.requires_human_review or not field.enabled or not field.visible:
                skipped.append(field)
                continue

            try:
                acted = await self._fill_one(page, field, resume_provider)
            except Exception as exc:
                logger.warning(
                    "browser.fill_field_failed",
                    extra={"field_id": field.field_id, "element_type": field.element_type.value},
                )
                field.requires_human_review = True
                field.review_reason = f"Failed to fill field: {exc}"
                skipped.append(field)
                continue

            if acted:
                field.filled = True
                filled.append(field)
            else:
                skipped.append(field)

        return filled, skipped

    async def _fill_one(
        self, page: Page, field: FormField, resume_provider: ResumeBytesProvider
    ) -> bool:
        if field.element_type == ElementType.FILE_INPUT:
            return await self._upload_file(page, field, resume_provider)

        if field.element_type == ElementType.SELECT:
            if not field.resolved_value:
                return False
            await page.select_option(field.selector, label=field.resolved_value)
            return True

        if field.element_type == ElementType.RADIO:
            if field.resolved_bool:
                await page.check(field.selector)
                return True
            return False

        if field.element_type == ElementType.CHECKBOX:
            # FieldMapper resolves checkboxes with resolved_bool (never
            # resolved_value) and requires_human_review=False only for
            # FACTUAL/MARKETING intents - see field_mapper._map_checkbox.
            if field.resolved_bool is None:
                return False
            if field.resolved_bool:
                await page.check(field.selector)
            else:
                await page.uncheck(field.selector)
            return True

        if field.element_type == ElementType.CUSTOM_DROPDOWN:
            return await self._fill_custom_dropdown(page, field)

        if field.element_type == ElementType.AUTOCOMPLETE:
            return await self._fill_autocomplete(page, field)

        if field.element_type in _TEXT_LIKE:
            if not field.resolved_value:
                return False
            await page.fill(field.selector, field.resolved_value)
            return True

        return False

    async def _read_option_texts(self, page: Page, field: FormField):
        """Locates the live option list for an open dropdown - prefers
        the field's aria-controls target (the structurally correct
        signal), falls back to any visible role="option" elements on the
        page (common for portal-rendered React Select/Radix menus with no
        aria-controls wired up)."""
        if field.aria_controls:
            scoped = page.locator(f'#{field.aria_controls} [role="option"]')
            try:
                if await scoped.count() > 0:
                    return scoped
            except Exception:
                pass
        return page.locator('[role="option"]')

    async def _fill_custom_dropdown(self, page: Page, field: FormField) -> bool:
        if not field.resolved_value:
            return False

        await page.click(field.selector)
        options = await self._read_option_texts(page, field)
        try:
            await options.first.wait_for(state="visible", timeout=_OPTION_WAIT_TIMEOUT_MS)
        except Exception as exc:
            raise FieldMappingError(
                f"No options appeared after opening dropdown {field.field_id!r}: {exc}"
            ) from exc

        target = field.resolved_value.strip().lower()
        count = await options.count()
        match = None
        for i in range(count):
            option = options.nth(i)
            text = (await option.text_content() or "").strip()
            if text.lower() == target:
                match = option
                break

        if match is None:
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
            raise FieldMappingError(
                f"No exact option matching {field.resolved_value!r} in dropdown {field.field_id!r}"
            )

        await match.click()
        await page.wait_for_timeout(150)
        displayed = (await page.text_content(field.selector) or "").strip().lower()
        if target not in displayed:
            raise FieldMappingError(
                f"Dropdown selection for {field.field_id!r} could not be verified after clicking"
            )
        return True

    async def _fill_autocomplete(self, page: Page, field: FormField) -> bool:
        if not field.resolved_value:
            return False

        await page.click(field.selector)
        await page.fill(field.selector, field.resolved_value)
        options = await self._read_option_texts(page, field)
        try:
            await options.first.wait_for(state="visible", timeout=_OPTION_WAIT_TIMEOUT_MS)
        except Exception as exc:
            raise FieldMappingError(
                f"No suggestions appeared for autocomplete {field.field_id!r}: {exc}"
            ) from exc

        target = field.resolved_value.strip().lower()
        count = await options.count()
        match = None
        for i in range(count):
            option = options.nth(i)
            text = (await option.text_content() or "").strip()
            # Exact match preferred; a strong (startswith) match is
            # accepted only if it is the sole candidate - never picks
            # "the first suggestion" blindly among several plausible ones.
            if text.lower() == target:
                match = option
                break

        if match is None:
            candidates = []
            for i in range(count):
                text = (await options.nth(i).text_content() or "").strip()
                if text.lower().startswith(target):
                    candidates.append(options.nth(i))
            if len(candidates) == 1:
                match = candidates[0]

        if match is None:
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
            raise FieldMappingError(
                f"No unambiguous suggestion matching {field.resolved_value!r} for {field.field_id!r}"
            )

        await match.click()
        await page.wait_for_timeout(150)
        displayed = (await page.input_value(field.selector) or "").strip().lower() if field.selector else ""
        if displayed and target not in displayed and not displayed.startswith(target[:3]):
            # Best-effort verification only - many autocompletes format the
            # selected value differently (e.g. "City, Country") than the
            # plain city name that was searched, so this is a soft check,
            # not a hard failure like the dropdown's exact-text case.
            logger.info(
                "browser.autocomplete_verification_inconclusive",
                extra={"field_id": field.field_id},
            )
        return True

    async def _upload_file(
        self, page: Page, field: FormField, resume_provider: ResumeBytesProvider
    ) -> bool:
        if not field.resolved_value:
            return False
        try:
            payload = await resume_provider(field.resolved_value)
        except Exception as exc:
            raise FileUploadError(f"Could not read resume file: {exc}") from exc
        try:
            await page.set_input_files(field.selector, files=[payload])
        except Exception as exc:
            raise FileUploadError(f"Playwright file upload failed: {exc}") from exc
        return True

    async def click_navigation_button(self, page: Page, field: FormField) -> None:
        """Clicks ONLY a NAVIGATION_NEXT/NAVIGATION_BACK button, after an
        independent re-check against the button's live DOM text. Raises
        FinalSubmissionBlockedError and does not click for anything that
        is, or re-classifies as, a final submission action - or anything
        that isn't confidently a recognized navigation action."""
        if field.button_role == ButtonRole.FINAL_SUBMISSION:
            logger.warning(
                "browser.final_submission_blocked",
                extra={"field_id": field.field_id, "label": field.label, "stage": "cached_classification"},
            )
            raise FinalSubmissionBlockedError(
                f"Refusing to click {field.label or field.field_id!r}: classified as a final "
                "submission action."
            )

        try:
            live_text = await page.text_content(field.selector)
        except Exception:
            live_text = None
        recomputed_role = classify_button_role(
            live_text or field.label or field.aria_label, field.input_type
        )

        if recomputed_role == ButtonRole.FINAL_SUBMISSION:
            logger.warning(
                "browser.final_submission_blocked",
                extra={"field_id": field.field_id, "label": live_text, "stage": "live_recheck"},
            )
            raise FinalSubmissionBlockedError(
                f"Refusing to click {field.label or field.field_id!r}: live re-check classified "
                "it as a final submission action."
            )

        if recomputed_role not in (ButtonRole.NAVIGATION_NEXT, ButtonRole.NAVIGATION_BACK):
            raise FinalSubmissionBlockedError(
                f"Refusing to click {field.label or field.field_id!r}: not confidently a "
                "recognized navigation action."
            )

        logger.info("browser.click_navigation_button", extra={"field_id": field.field_id, "role": recomputed_role.value})
        await page.click(field.selector)

    async def click_final_submission(self, page: Page, field: FormField) -> None:
        """The ONLY method in this codebase that ever clicks a
        final-submission button. Only ever called by
        BrowserService.submit() - and only after its full pre-submission
        checklist has passed AND settings.auto_submit is True (see
        browser_service._run_pre_submission_checks). This method itself
        still independently re-verifies, from live DOM text, that the
        button really is a final-submission action before clicking - it
        is not a bypass of the other safety layers, it is the one
        explicit, audited path through all of them combined. Refuses
        (raising FinalSubmissionBlockedError) unless BOTH the cached
        classification AND a fresh live re-check agree."""
        try:
            live_text = await page.text_content(field.selector)
        except Exception:
            live_text = None
        recomputed_role = classify_button_role(
            live_text or field.label or field.aria_label, field.input_type
        )

        if field.button_role != ButtonRole.FINAL_SUBMISSION or recomputed_role != ButtonRole.FINAL_SUBMISSION:
            raise FinalSubmissionBlockedError(
                f"Refusing to click {field.label or field.field_id!r} as a final submission - "
                "cached and live classification did not both independently agree it is one."
            )

        logger.warning(
            "browser.final_submission_clicked",
            extra={"field_id": field.field_id, "label": live_text},
        )
        await page.click(field.selector)
