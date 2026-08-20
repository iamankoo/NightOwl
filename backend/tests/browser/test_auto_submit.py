"""Phase 5.5 AUTO_SUBMIT tests - the most safety-critical part of this
phase. AUTO_SUBMIT=false (default) must preserve Phase 5's exact
FINAL_SUBMISSION_BLOCKED behavior unconditionally. AUTO_SUBMIT=true must
still refuse to click unless every one of the 11 pre-submission checks
passes, and a click with no detectable confirmation must be reported as
SUBMISSION_UNCONFIRMED, never as a false SUBMITTED.
"""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import SessionStatus
from app.core.config import Settings, get_settings
from tests.browser.conftest import human_review_handler, make_field_mapper, make_profile


def _settings(**overrides) -> Settings:
    return get_settings().model_copy(update=overrides)


def _service(browser_manager, page_inspector, form_detector, form_filler, settings, mapper=None) -> BrowserService:
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        mapper or make_field_mapper(human_review_handler),
        form_filler,
        SessionStore(),
        settings,
    )


async def test_auto_submit_false_blocks_final_submission_and_leaves_it_manual(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    settings = _settings(auto_submit=False)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)
    session = await service.open_url(f"{fixture_server_url}/auto_submit_form.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    session, check_result, submission_result = await service.submit(session.session_id)

    assert check_result.passed is False
    assert submission_result is None
    assert "AUTO_SUBMIT is disabled" in check_result.failure_reasons[0]
    assert session.current_url.endswith("auto_submit_form.html")  # never navigated away

    await service.close(session.session_id)


async def test_auto_submit_true_missing_required_field_prevents_submission(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()  # first_name left None -> required field unresolved
    db_session.add(profile)
    await db_session.flush()

    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)
    session = await service.open_url(f"{fixture_server_url}/auto_submit_form.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    session, check_result, submission_result = await service.submit(session.session_id)

    assert check_result.passed is False
    assert check_result.checks["required_fields_resolved"] is False
    assert submission_result is None
    assert session.status == SessionStatus.WAITING_FOR_HUMAN
    assert session.current_url.endswith("auto_submit_form.html")

    await service.close(session.session_id)


async def test_auto_submit_true_human_review_field_prevents_submission(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    # first_name is on file (so the required-field check alone would
    # pass), but the "I certify..." checkbox is a legal declaration with
    # no pre-approved policy - it must still block submission.
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)
    session = await service.open_url(f"{fixture_server_url}/auto_submit_form.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    session, check_result, submission_result = await service.submit(session.session_id)

    assert check_result.passed is False
    assert check_result.checks["no_human_review_pending"] is False
    assert submission_result is None

    await service.close(session.session_id)


async def test_auto_submit_true_captcha_prevents_submission(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)
    session = await service.open_url(f"{fixture_server_url}/captcha_page.html")

    check_result, submit_button = await service._run_pre_submission_checks(session.session_id)
    assert check_result.checks["no_captcha_active"] is False

    await service.close(session.session_id)


async def test_auto_submit_true_authentication_required_prevents_submission(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url
):
    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)
    session = await service.open_url(f"{fixture_server_url}/login_page.html")

    check_result, submit_button = await service._run_pre_submission_checks(session.session_id)
    assert check_result.checks["authentication_complete"] is False

    await service.close(session.session_id)


async def test_auto_submit_true_all_checks_pass_submits_and_confirms(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._allowed_consent_declarations = {"i certify that the information provided is accurate."}
    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/auto_submit_form.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    session, check_result, submission_result = await service.submit(session.session_id)

    assert check_result.passed is True
    assert submission_result is not None
    assert submission_result.submitted is True
    assert submission_result.confirmed is True
    assert session.status == SessionStatus.SUBMITTED
    assert "auto_submit_confirmation.html" in session.current_url

    await service.close(session.session_id)


async def test_unconfirmed_submission_is_never_reported_as_successful(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings)

    session = await service.open_url(f"{fixture_server_url}/auto_submit_form_no_confirmation.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    session, check_result, submission_result = await service.submit(session.session_id)

    assert check_result.passed is True
    assert submission_result is not None
    assert submission_result.submitted is True
    assert submission_result.confirmed is False
    assert session.status == SessionStatus.SUBMISSION_UNCONFIRMED
    assert any("could not be reliably confirmed" in e.reason for e in session.intervention_events)

    await service.close(session.session_id)


async def test_domain_mismatch_prevents_submission(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._allowed_consent_declarations = {"i certify that the information provided is accurate."}
    settings = _settings(auto_submit=True)
    service = _service(browser_manager, page_inspector, form_detector, form_filler, settings, mapper=mapper)

    session = await service.open_url(f"{fixture_server_url}/auto_submit_form.html")
    await service.analyze_form(session.session_id)
    await service.fill(db_session, storage, session.session_id, None, None)

    # Simulate an unexpected cross-domain redirect having happened.
    session.origin_domain = "some-other-domain.example"

    check_result, submit_button = await service._run_pre_submission_checks(session.session_id)
    assert check_result.checks["domain_matches_session"] is False

    await service.close(session.session_id)
