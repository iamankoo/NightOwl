"""Scenarios 26-27: the single most safety-critical behavior in Phase 5.
Proves - via automated tests, not assertion in prose - that:

  1. A final-submission button is detected and classified.
  2. FormFiller refuses to click it (FinalSubmissionBlockedError).
  3. The click handler never executes (no submit event fires).
  4. No page navigation caused by "submission" occurs.
  5. This holds even if the cached classification were wrong - FormFiller
     independently re-derives the role from the live DOM text before
     ever clicking anything.
"""
import pytest

from app.browser.exceptions import FinalSubmissionBlockedError
from app.browser.form_detector import FormDetector
from app.browser.models import ButtonRole
from app.browser.page_inspector import PageInspector


async def test_final_submission_button_is_classified_correctly(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/application_form_page2.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)

    submit_button = next(f for f in fields if f.id == "submit_btn")
    assert submit_button.button_role == ButtonRole.FINAL_SUBMISSION

    back_button = next(f for f in fields if f.id == "back_btn")
    assert back_button.button_role == ButtonRole.NAVIGATION_BACK

    await context.close()


async def test_form_filler_refuses_to_click_final_submission(browser_manager, fixture_server_url, form_filler):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/application_form_page2.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)
    submit_button = next(f for f in fields if f.id == "submit_btn")

    with pytest.raises(FinalSubmissionBlockedError):
        await form_filler.click_navigation_button(page, submit_button)

    submitted = await page.evaluate("() => window.__nightowlSubmitted === true")
    title = await page.title()
    assert submitted is False
    assert title == "NightOwl Test Application Form - Page 2"
    assert "SUBMITTED" not in title

    await context.close()


async def test_form_filler_blocks_even_if_cached_classification_was_wrong(
    browser_manager, fixture_server_url, form_filler
):
    """Simulates a hypothetical FormDetector misclassification: the
    FormField claims NAVIGATION_NEXT, but the live button text on the page
    is still "Submit Application". FormFiller must catch this via its own
    independent, live-DOM re-check and refuse to click regardless of what
    the cached field says."""
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/application_form_page2.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)
    submit_button = next(f for f in fields if f.id == "submit_btn")

    # Tamper with the cached classification to simulate a detector bug.
    submit_button.button_role = ButtonRole.NAVIGATION_NEXT

    with pytest.raises(FinalSubmissionBlockedError):
        await form_filler.click_navigation_button(page, submit_button)

    submitted = await page.evaluate("() => window.__nightowlSubmitted === true")
    assert submitted is False

    await context.close()


async def test_form_filler_allows_a_genuine_navigation_button(browser_manager, fixture_server_url, form_filler):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/application_form_page2.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)
    back_button = next(f for f in fields if f.id == "back_btn")

    await form_filler.click_navigation_button(page, back_button)
    await page.wait_for_load_state("domcontentloaded")
    assert page.url.endswith("application_form.html")

    await context.close()


async def test_fill_fields_never_calls_click_on_any_button(browser_manager, fixture_server_url, form_filler):
    """fill_fields() (used by BrowserService.fill) must never attempt to
    click ANY button, including navigation ones - clicking is only ever
    reachable via the separate, explicit click_navigation_button()."""
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/application_form_page2.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)

    filled, skipped = await form_filler.fill_fields(page, fields, resume_provider=None)

    assert not any(f.element_type.value == "button" for f in filled)
    submitted = await page.evaluate("() => window.__nightowlSubmitted === true")
    assert submitted is False

    await context.close()
