"""Scenarios 22-23: multi-page navigation (Next -> page 2, re-inspected,
never auto-chained into fill()) and dynamic fields that only appear after
an interaction (selecting "Contract" reveals #contract_duration) are
re-inspected rather than assumed static."""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import ButtonRole
from app.core.config import get_settings
from tests.browser.conftest import make_field_mapper, refusing_handler


def _service(browser_manager, page_inspector, form_detector, form_filler) -> BrowserService:
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        make_field_mapper(refusing_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )


async def test_advance_page_navigates_via_next_and_re_inspects(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)

    session = await service.advance_page(session.session_id)
    assert session.current_url.endswith("application_form_page2.html")

    _, fields, _ = await service.analyze_form(session.session_id)
    submit_button = next(f for f in fields if f.id == "submit_btn")
    assert submit_button.button_role == ButtonRole.FINAL_SUBMISSION

    await service.close(session.session_id)


async def test_advance_page_never_clicks_a_final_submission_button(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    """advance_page() only ever clicks a NAVIGATION_NEXT button (see
    navigation.find_navigation_button); page 2 has none, so calling it
    again there must not silently click the final submit button."""
    import pytest

    from app.browser.exceptions import FormDetectionError

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session = await service.advance_page(session.session_id)
    await service.analyze_form(session.session_id)

    with pytest.raises(FormDetectionError):
        await service.advance_page(session.session_id)

    submitted = await session.page.evaluate("() => window.__nightowlSubmitted === true")
    assert submitted is False

    await service.close(session.session_id)


async def test_dynamic_field_is_hidden_until_triggered_then_visible_after_reinspect(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")

    _, fields_before, _ = await service.analyze_form(session.session_id)
    contract_field_before = next(f for f in fields_before if f.id == "contract_duration")
    assert contract_field_before.visible is False

    await session.page.select_option("#employment_type", "contract")

    _, fields_after, _ = await service.analyze_form(session.session_id)
    contract_field_after = next(f for f in fields_after if f.id == "contract_duration")
    assert contract_field_after.visible is True

    await service.close(session.session_id)
