"""Phase 5.5 checkbox intelligence tests: factual checkboxes resolved
from candidate data (both true and false), legal/consent declarations
requiring human review by default (and honoring an explicit
user-approved allow-list), marketing checkboxes left unchecked by
default policy, and genuinely unknown checkboxes routed to human
review rather than guessed."""
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.models import CheckboxIntent
from app.core.config import get_settings
from app.models.skill import Skill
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


async def test_factual_checkbox_true_is_automatically_checked(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    profile.relocation_preference = "yes"
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    relocate = next(f for f in filled + skipped if f.id == "relocate_checkbox")
    assert relocate.checkbox_intent == CheckboxIntent.FACTUAL
    assert relocate.resolved_bool is True
    assert relocate.requires_human_review is False
    assert relocate.filled is True

    is_checked = await session.page.is_checked("#relocate_checkbox")
    assert is_checked is True

    await service.close(session.session_id)


async def test_factual_checkbox_false_is_automatically_unchecked(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    profile.remote_preference = "onsite"  # not "remote" -> the "open to remote work" checkbox resolves False
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    remote = next(f for f in filled + skipped if f.id == "remote_checkbox")
    assert remote.checkbox_intent == CheckboxIntent.FACTUAL
    assert remote.resolved_bool is False
    assert remote.requires_human_review is False

    is_checked = await session.page.is_checked("#remote_checkbox")
    assert is_checked is False

    await service.close(session.session_id)


async def test_skill_based_checkbox_checked_when_skill_on_file(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    db_session.add(profile)
    db_session.add(Skill(name="Python", category=None))
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    python_cb = next(f for f in filled + skipped if f.id == "python_checkbox")
    assert python_cb.checkbox_intent == CheckboxIntent.FACTUAL
    assert python_cb.resolved_bool is True
    assert python_cb.requires_human_review is False
    assert await session.page.is_checked("#python_checkbox") is True

    await service.close(session.session_id)


async def test_unknown_checkbox_requires_human_review(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    license_cb = next(f for f in filled + skipped if f.id == "license_checkbox")
    assert license_cb.checkbox_intent == CheckboxIntent.UNKNOWN
    assert license_cb.requires_human_review is True
    assert await session.page.is_checked("#license_checkbox") is False

    await service.close(session.session_id)


async def test_legal_declaration_checkbox_requires_human_review_by_default(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    certify = next(f for f in filled + skipped if f.id == "certify_checkbox")
    assert certify.checkbox_intent == CheckboxIntent.CONSENT_LEGAL
    assert certify.requires_human_review is True
    assert await session.page.is_checked("#certify_checkbox") is False

    await service.close(session.session_id)


async def test_legal_declaration_checkbox_auto_checked_when_explicitly_pre_approved(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    db_session.add(profile)
    await db_session.flush()

    mapper = make_field_mapper(human_review_handler)
    mapper._allowed_consent_declarations = {"i certify that the information provided is accurate."}
    service = _service(browser_manager, page_inspector, form_detector, form_filler, mapper=mapper)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    certify = next(f for f in filled + skipped if f.id == "certify_checkbox")
    assert certify.requires_human_review is False
    assert certify.resolved_bool is True
    assert await session.page.is_checked("#certify_checkbox") is True

    await service.close(session.session_id)


async def test_marketing_checkbox_left_unchecked_by_default(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile()
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/advanced_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    marketing = next(f for f in filled + skipped if f.id == "marketing_checkbox")
    assert marketing.checkbox_intent == CheckboxIntent.MARKETING
    assert marketing.resolved_bool is False
    assert marketing.requires_human_review is False
    assert await session.page.is_checked("#marketing_checkbox") is False

    await service.close(session.session_id)
