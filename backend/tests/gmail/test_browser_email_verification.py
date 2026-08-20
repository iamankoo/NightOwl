"""Real-Chromium tests: detecting an application's "check your email"
prompt, and BrowserService.enter_verification_code() filling an OTP and
continuing - against local fixture pages only (see
tests/gmail/fixtures/), never a real job site.
"""
import pytest

from app.browser.exceptions import FormDetectionError
from app.browser.models import SessionStatus
from tests.gmail.conftest import make_browser_service


async def test_detects_single_field_otp_prompt(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/otp_entry_single_field.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION


async def test_detects_link_only_prompt(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/check_email_link_prompt.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION


async def test_enter_verification_code_fills_single_field_and_continues(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/otp_entry_single_field.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION

    updated = await service.enter_verification_code(session.session_id, "482913")

    assert updated.status == SessionStatus.READY


async def test_enter_verification_code_finds_labeled_field_among_several(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/otp_entry_labeled_field.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION

    updated = await service.enter_verification_code(session.session_id, "112233")

    assert updated.status == SessionStatus.READY


async def test_enter_verification_code_stays_paused_on_invalid_code(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/otp_entry_invalid_stays.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION

    updated = await service.enter_verification_code(session.session_id, "000000")

    # The fixture's "invalid code" page still shows the check-email
    # prompt afterward - NightOwl must never claim success just because
    # it filled something and clicked something.
    assert updated.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION


async def test_navigating_to_a_verification_link_resolves_the_prompt(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    session = await service.open_url(f"{fixture_server_url}/check_email_link_prompt.html")
    assert session.status == SessionStatus.WAITING_FOR_EMAIL_VERIFICATION

    updated = await service.navigate(session.session_id, f"{fixture_server_url}/verification_success.html")

    assert updated.status == SessionStatus.READY


async def test_enter_verification_code_raises_when_no_plausible_field(browser_manager, browser_settings, fixture_server_url):
    service = make_browser_service(browser_manager, browser_settings)
    # The link-only prompt has NO form field at all.
    session = await service.open_url(f"{fixture_server_url}/check_email_link_prompt.html")

    with pytest.raises(FormDetectionError):
        await service.enter_verification_code(session.session_id, "482913")
