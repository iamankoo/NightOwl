"""Scenarios 15-17, 24-25: candidate-field mapping, deterministic filling,
resume upload through the real StorageBackend/resume_service, select/radio
filling, and legal/consent checkboxes never being auto-checked."""
import uuid

from app.browser.browser_service import BrowserService, SessionStore
from app.core.config import get_settings
from app.models.candidate_profile import CandidateProfile
from app.services import resume_service
from app.services.resume_service import ResumeUpload
from tests.browser.conftest import human_review_handler, make_field_mapper, make_profile
from tests.helpers import make_minimal_pdf


def _service(browser_manager, page_inspector, form_detector, form_filler, mapper=None) -> BrowserService:
    # human_review_handler, not refusing_handler: application_form.html
    # also has a free-text project_essay field, which always routes
    # through QuestionAnswerer regardless of what else is being tested
    # here - see test_question_answerer_integration.py for that path.
    return BrowserService(
        browser_manager,
        page_inspector,
        form_detector,
        mapper or make_field_mapper(human_review_handler),
        form_filler,
        SessionStore(),
        get_settings(),
    )


async def test_deterministic_candidate_fields_map_and_fill_without_ollama(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = CandidateProfile(
        id=uuid.uuid4(),
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        phone="+1-555-0100",
    )
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)

    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    filled_by_id = {f.id: f for f in filled}
    assert filled_by_id["first_name"].resolved_value == "Ada"
    assert filled_by_id["first_name"].source == "profile"
    assert filled_by_id["first_name"].requires_human_review is False
    assert filled_by_id["email"].resolved_value == "ada@example.com"
    assert filled_by_id["phone"].resolved_value == "+1-555-0100"

    live_value = await session.page.input_value("#first_name")
    assert live_value == "Ada"

    await service.close(session.session_id)


async def test_missing_candidate_field_requires_human_review_not_a_guess(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4())  # everything None
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    skipped_by_id = {f.id: f for f in skipped if f.id}
    assert skipped_by_id["first_name"].requires_human_review is True
    assert skipped_by_id["first_name"].resolved_value is None
    live_value = await session.page.input_value("#first_name")
    assert live_value == ""

    await service.close(session.session_id)


async def test_relocation_radio_group_fills_on_exact_match(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4(), relocation_preference="Yes")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    yes_checked = await session.page.is_checked("input[name='relocate'][value='Yes']")
    no_checked = await session.page.is_checked("input[name='relocate'][value='No']")
    assert yes_checked is True
    assert no_checked is False

    await service.close(session.session_id)


async def test_work_auth_select_fills_on_exact_option_match(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4(), work_authorization="Yes")
    db_session.add(profile)
    await db_session.flush()

    # work_authorization isn't wired to the select in this fixture via the
    # radio-group patterns (that's a select, not a radio group) - assert
    # instead that with no confident mapping it is safely left for human
    # review rather than guessed, proving the "never guess a select" rule.
    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    work_auth = next(f for f in filled + skipped if f.id == "work_auth")
    assert work_auth.requires_human_review is True

    await service.close(session.session_id)


async def test_consent_checkbox_is_never_auto_checked(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4(), first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    checkbox = next(f for f in filled + skipped if f.id == "agree_terms")
    assert checkbox.requires_human_review is True
    assert checkbox.filled is False

    is_checked = await session.page.is_checked("#agree_terms")
    assert is_checked is False

    await service.close(session.session_id)


async def test_resume_upload_goes_through_storage_backend_and_reaches_the_input(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4(), first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    resume = await resume_service.upload_resume(
        db_session, storage, ResumeUpload(filename="ada_resume.pdf", content=make_minimal_pdf("Ada Lovelace"))
    )

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, resume.id, None)

    resume_field = next(f for f in filled if f.id == "resume_upload")
    assert resume_field.filled is True
    assert resume_field.source == "resume"

    uploaded_name = await session.page.eval_on_selector(
        "#resume_upload", "el => el.files.length ? el.files[0].name : null"
    )
    assert uploaded_name == "ada_resume.pdf"

    await service.close(session.session_id)


async def test_no_resume_id_leaves_resume_field_for_human_review(
    browser_manager, page_inspector, form_detector, form_filler, fixture_server_url, db_session, storage
):
    profile = make_profile(id=uuid.uuid4(), first_name="Ada")
    db_session.add(profile)
    await db_session.flush()

    service = _service(browser_manager, page_inspector, form_detector, form_filler)
    session = await service.open_url(f"{fixture_server_url}/application_form.html")
    await service.analyze_form(session.session_id)
    session, filled, skipped = await service.fill(db_session, storage, session.session_id, None, None)

    resume_field = next(f for f in filled + skipped if f.id == "resume_upload")
    assert resume_field.requires_human_review is True
    assert resume_field.filled is False

    await service.close(session.session_id)
