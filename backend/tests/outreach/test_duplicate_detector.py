from app.db.repositories import outreach_email_repository
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import OutreachType
from app.models.outreach_email import OutreachEmailStatus
from app.outreach.duplicate_detector import find_recent_duplicate


async def _create(db, **overrides):
    defaults = dict(
        recipient_email="recruiter@acme.com",
        recipient_name=None,
        company_name="Acme",
        role_title="Backend Engineer",
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        subject="Subject",
        body="Body",
        status=OutreachEmailStatus.SENT,
    )
    defaults.update(overrides)
    return await outreach_email_repository.create(db, **defaults)


async def test_sent_email_to_same_recipient_company_role_is_a_duplicate(db_session):
    await _create(db_session)

    duplicate = await find_recent_duplicate(db_session, "recruiter@acme.com", "Acme", "Backend Engineer")

    assert duplicate is not None


async def test_different_role_is_not_a_duplicate(db_session):
    await _create(db_session, role_title="Backend Engineer")

    duplicate = await find_recent_duplicate(db_session, "recruiter@acme.com", "Acme", "Frontend Engineer")

    assert duplicate is None


async def test_failed_prior_attempt_is_not_a_duplicate(db_session):
    await _create(db_session, status=OutreachEmailStatus.FAILED)

    duplicate = await find_recent_duplicate(db_session, "recruiter@acme.com", "Acme", "Backend Engineer")

    assert duplicate is None


async def test_cancelled_prior_attempt_is_not_a_duplicate(db_session):
    await _create(db_session, status=OutreachEmailStatus.CANCELLED)

    duplicate = await find_recent_duplicate(db_session, "recruiter@acme.com", "Acme", "Backend Engineer")

    assert duplicate is None


async def test_exclude_id_omits_the_draft_being_checked(db_session):
    created = await _create(db_session, status=OutreachEmailStatus.AWAITING_APPROVAL)

    duplicate = await find_recent_duplicate(
        db_session, "recruiter@acme.com", "Acme", "Backend Engineer", exclude_id=created.id
    )

    assert duplicate is None
