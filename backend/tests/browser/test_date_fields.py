"""Phase 5.5 date/datetime/month/time field tests - deterministic
availability-date calculation (notice period, immediate joiner) applied
to real native HTML date-family inputs, and the "never guess" rule for
fields the calculator/mapper cannot confidently resolve."""
from datetime import date

from app.browser.browser_service import BrowserService, SessionStore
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


async def test_notice_period_calculation_fills_date_input(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(notice_period_days=30, notice_period_unit="days")
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._today = lambda: date(2026, 8, 17)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    start_date = next(f for f in filled + skipped if f.id == "start_date")
    assert start_date.resolved_value == "2026-09-16"
    assert start_date.filled is True

    live_value = await session.page.input_value("#start_date")
    assert live_value == "2026-09-16"

    await service.close(session.session_id)


async def test_immediate_joiner_fills_date_input_with_reference_date(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(immediate_joiner=True)
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._today = lambda: date(2026, 8, 17)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    start_date = next(f for f in filled + skipped if f.id == "start_date")
    assert start_date.resolved_value == "2026-08-17"

    await service.close(session.session_id)


async def test_month_input_filled_from_computed_availability(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(notice_period_days=2, notice_period_unit="weeks")
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._today = lambda: date(2026, 8, 17)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    month_field = next(f for f in filled + skipped if f.id == "start_month")
    assert month_field.resolved_value == "2026-08"  # 2026-08-31, formatted as YYYY-MM
    assert month_field.filled is True

    await service.close(session.session_id)


async def test_datetime_local_filled_when_preferred_time_on_file(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(immediate_joiner=True, preferred_start_time="09:30")
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._today = lambda: date(2026, 8, 17)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    dt_field = next(f for f in filled + skipped if f.id == "start_datetime")
    assert dt_field.resolved_value == "2026-08-17T09:30"
    assert dt_field.filled is True

    await service.close(session.session_id)


async def test_datetime_local_without_preferred_time_requires_human_review(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(immediate_joiner=True)  # no preferred_start_time
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    dt_field = next(f for f in filled + skipped if f.id == "start_datetime")
    assert dt_field.requires_human_review is True
    assert dt_field.filled is False

    await service.close(session.session_id)


async def test_time_input_filled_from_preferred_start_time(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(preferred_start_time="14:00")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    time_field = next(f for f in filled + skipped if f.id == "preferred_time")
    assert time_field.resolved_value == "14:00"
    assert time_field.filled is True

    live_value = await session.page.input_value("#preferred_time")
    assert live_value == "14:00"

    await service.close(session.session_id)


async def test_missing_availability_data_requires_human_review_not_a_guess(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()  # no notice period, no immediate_joiner, no earliest_joining_date
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    start_date = next(f for f in filled + skipped if f.id == "start_date")
    assert start_date.requires_human_review is True
    assert start_date.filled is False
    assert await session.page.input_value("#start_date") == ""

    await service.close(session.session_id)


async def test_unrelated_date_field_is_not_guessed(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    # A date input whose label doesn't hint at availability at all - even
    # with a full notice-period configuration on file, NightOwl must not
    # assume every date field means "when can you start".
    profile = make_profile(notice_period_days=10, notice_period_unit="days")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    random_date = next(f for f in filled + skipped if f.id == "random_date")
    assert random_date.requires_human_review is True
    assert random_date.filled is False

    await service.close(session.session_id)
