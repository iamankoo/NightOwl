"""Phase 5.5 custom dropdown (React Select/Radix/MUI-style role="combobox"
trigger + role="listbox"/"option" popup) and autocomplete (type-to-search
combobox) tests. Both open the real live control, read its actual
options, and only ever select on an exact/unambiguous match - never
"click the first suggestion"."""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.exceptions import FieldMappingError
from app.browser.form_detector import FormDetector
from app.browser.models import ElementType
from app.browser.page_inspector import PageInspector
from app.core.config import get_settings
from tests.browser.conftest import human_review_handler, make_field_mapper, make_profile


def _service(browser_manager, page_inspector, form_detector, form_filler, mapper=None) -> BrowserService:
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        mapper or make_field_mapper(human_review_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )


async def test_custom_dropdown_is_detected_as_such(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/advanced_form.html")
    inspector = PageInspector()
    detector = FormDetector()
    raw = await inspector.extract_elements(page)
    fields = detector.build_fields(raw, page.url)

    dropdown = next(f for f in fields if f.id == "country_dropdown")
    assert dropdown.element_type == ElementType.CUSTOM_DROPDOWN
    assert dropdown.aria_controls == "country_listbox"

    autocomplete = next(f for f in fields if f.id == "city_autocomplete")
    assert autocomplete.element_type == ElementType.AUTOCOMPLETE

    await context.close()


async def test_custom_dropdown_opens_matches_and_selects_exact_option(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(country="India")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    country = next(f for f in filled + skipped if f.id == "country_dropdown")
    assert country.filled is True
    assert country.requires_human_review is False

    displayed = await session.page.text_content("#country_dropdown")
    assert displayed.strip() == "India"
    # The popup must be closed again after selection, not left open.
    is_listbox_visible = await session.page.is_visible("#country_listbox")
    assert is_listbox_visible is False

    await service.close(session.session_id)


async def test_custom_dropdown_no_match_raises_and_routes_to_human_review(
    browser_manager, fixture_server_url, form_filler
):
    from app.browser.models import FormField, SelectorStrategy

    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/advanced_form.html")

    field = FormField(
        field_id="country_dropdown",
        element_type=ElementType.CUSTOM_DROPDOWN,
        input_type=None,
        name=None,
        id="country_dropdown",
        label="Country",
        placeholder=None,
        aria_label="Country",
        required=False,
        visible=True,
        enabled=True,
        options=[],
        selector_strategy=SelectorStrategy.ID,
        selector="#country_dropdown",
        page_url=page.url,
        aria_controls="country_listbox",
        resolved_value="Germany",  # not one of the fixture's options
    )

    raised = False
    try:
        await form_filler._fill_custom_dropdown(page, field)
    except FieldMappingError:
        raised = True
    assert raised is True

    await context.close()


async def test_autocomplete_types_query_and_selects_exact_suggestion(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(city="New York")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    city = next(f for f in filled + skipped if f.id == "city_autocomplete")
    assert city.filled is True
    assert city.requires_human_review is False

    live_value = await session.page.input_value("#city_autocomplete")
    assert live_value == "New York"

    await service.close(session.session_id)


async def test_autocomplete_ambiguous_suggestions_are_never_blindly_picked(
    browser_manager, fixture_server_url, form_filler
):
    from app.browser.models import FormField, SelectorStrategy

    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/advanced_form.html")

    field = FormField(
        field_id="city_autocomplete",
        element_type=ElementType.AUTOCOMPLETE,
        input_type="text",
        name="city_autocomplete",
        id="city_autocomplete",
        label="City",
        placeholder=None,
        aria_label=None,
        required=False,
        visible=True,
        enabled=True,
        options=[],
        selector_strategy=SelectorStrategy.ID,
        selector="#city_autocomplete",
        page_url=page.url,
        aria_controls="city_suggestions",
        # "New" matches "New York", "New Delhi", AND "Newark" in the
        # fixture - genuinely ambiguous, must never guess one.
        resolved_value="New",
    )

    raised = False
    try:
        await form_filler._fill_autocomplete(page, field)
    except FieldMappingError:
        raised = True
    assert raised is True

    await context.close()
