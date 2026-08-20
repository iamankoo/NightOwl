"""Scenarios 4-14: URL open (http/https), invalid URL rejection, page
metadata extraction, and per-element-type field detection (text,
textarea, select, radio, checkbox, file, label/placeholder/ARIA/required
mapping)."""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import ButtonRole, ElementType, FilePurpose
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


async def test_http_url_opens_and_metadata_is_extracted(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    assert session.current_url.startswith("http://")
    assert session.title == "NightOwl Test Application Form"
    await service.close(session.session_id)


async def test_https_scheme_is_accepted_by_validation(browser_manager, page_inspector, form_detector, form_filler):
    from app.browser.browser_service import _validate_url

    assert _validate_url("https://example.com/apply") == "https://example.com/apply"


async def test_field_detection_covers_all_input_types(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    _, fields, confidence = await service.analyze_form(session.session_id)

    by_id = {f.id: f for f in fields if f.id}

    assert by_id["first_name"].element_type == ElementType.TEXT_INPUT
    assert by_id["first_name"].label == "First Name"
    assert by_id["first_name"].required is True

    assert by_id["email"].element_type == ElementType.EMAIL_INPUT
    assert by_id["phone"].element_type == ElementType.PHONE_INPUT

    assert by_id["project_essay"].element_type == ElementType.TEXTAREA
    assert by_id["project_essay"].label == "Describe a project relevant to this position"

    assert by_id["work_auth"].element_type == ElementType.SELECT
    assert "Yes" in by_id["work_auth"].options and "No" in by_id["work_auth"].options

    radios = [f for f in fields if f.element_type == ElementType.RADIO]
    assert len(radios) == 2
    assert {r.label for r in radios} == {"Yes", "No"}
    assert all(r.question == "Are you willing to relocate?" for r in radios)

    checkbox = next(f for f in fields if f.element_type == ElementType.CHECKBOX)
    assert "agree to the terms" in checkbox.label

    file_field = by_id["resume_upload"]
    assert file_field.element_type == ElementType.FILE_INPUT
    assert file_field.file_purpose == FilePurpose.RESUME

    next_button = next(f for f in fields if f.element_type == ElementType.BUTTON and f.label == "Next")
    assert next_button.button_role == ButtonRole.NAVIGATION_NEXT

    assert confidence > 0.0
    await service.close(session.session_id)


async def test_required_visible_enabled_flags_are_detected(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    _, fields, _ = await service.analyze_form(session.session_id)

    by_id = {f.id: f for f in fields if f.id}
    assert by_id["first_name"].required is True
    assert by_id["address"].required is False
    assert by_id["first_name"].visible is True
    assert by_id["first_name"].enabled is True
    # Hidden until the "Contract" employment type is chosen - never
    # assumed always-visible.
    assert by_id["contract_duration"].visible is False

    await service.close(session.session_id)
