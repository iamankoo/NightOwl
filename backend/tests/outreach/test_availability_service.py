"""CandidateAvailabilityService tests (Phase 6D spec section 37, items
10-15): internship/full-time-remote/full-time-on-site availability, the
before/after a stored date transition, hybrid with no rule -> human
review, and that nothing is ever hardcoded/guessed.
"""
from datetime import date

import pytest
from sqlalchemy import delete

from app.db.repositories import availability_rule_repository
from app.models.candidate_availability_rule import CandidateAvailabilityRule, OpportunityType, WorkMode
from app.models.candidate_profile import CandidateProfile
from app.outreach.availability_service import CandidateAvailabilityService


@pytest.fixture(autouse=True)
async def _clear_seeded_availability_rules(db_session):
    """The Phase 6D migration seeds real candidate availability rules into
    the shared dev database (see alembic/versions/8c8990c1b7ba_*.py), and a
    real candidate profile may already exist from prior interactive use of
    NightOwl - neither is a test fixture. Clearing them here happens
    INSIDE this test's own savepoint transaction (see
    conftest.py::db_session), so it's rolled back afterward and never
    actually deletes real data; it just keeps each test's assertions
    isolated to the rows it creates itself.
    """
    await db_session.execute(delete(CandidateAvailabilityRule))
    await db_session.execute(delete(CandidateProfile))


async def test_internship_is_immediately_available(db_session):
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.INTERNSHIP, WorkMode.REMOTE)

    assert result.available is True
    assert result.availability_date is None
    assert result.human_review_required is False
    assert result.source == "rule"


async def test_full_time_remote_is_immediately_available(db_session):
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE, available_immediately=True
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.FULL_TIME, WorkMode.REMOTE)

    assert result.available is True
    assert result.availability_date is None


async def test_full_time_on_site_before_available_from_date_is_unavailable(db_session):
    await availability_rule_repository.create(
        db_session,
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.ON_SITE,
        available_immediately=False,
        available_from=date(2026, 12, 15),
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(
        db_session, OpportunityType.FULL_TIME, WorkMode.ON_SITE, today=date(2026, 8, 17)
    )

    assert result.available is False
    assert result.availability_date == date(2026, 12, 15)
    assert result.human_review_required is False


async def test_full_time_on_site_after_available_from_date_is_available(db_session):
    await availability_rule_repository.create(
        db_session,
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.ON_SITE,
        available_immediately=False,
        available_from=date(2026, 12, 15),
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(
        db_session, OpportunityType.FULL_TIME, WorkMode.ON_SITE, today=date(2026, 12, 15)
    )

    assert result.available is True
    assert result.availability_date == date(2026, 12, 15)


async def test_hybrid_with_no_rule_requires_human_review_and_invents_nothing(db_session):
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE, available_immediately=True
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.FULL_TIME, WorkMode.HYBRID)

    assert result.human_review_required is True
    assert result.available is False
    assert result.availability_date is None
    assert result.source == "unresolved"


async def test_exact_work_mode_rule_takes_priority_over_wildcard(db_session):
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.FULL_TIME, work_mode=None, available_immediately=False, available_from=date(2026, 1, 1)
    )
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE, available_immediately=True
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.FULL_TIME, WorkMode.REMOTE)

    assert result.available is True
    assert result.availability_date is None


async def test_no_rule_and_no_profile_data_requires_human_review(db_session):
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.RESEARCH, WorkMode.UNSPECIFIED)

    assert result.human_review_required is True
    assert result.source == "unresolved"


async def test_incomplete_rule_requires_human_review(db_session):
    await availability_rule_repository.create(
        db_session,
        opportunity_type=OpportunityType.CONTRACT,
        work_mode=None,
        available_immediately=False,
        available_from=None,
    )
    service = CandidateAvailabilityService()

    result = await service.is_available(db_session, OpportunityType.CONTRACT, WorkMode.UNSPECIFIED)

    assert result.human_review_required is True


async def test_snapshot_returns_one_result_per_rule(db_session):
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.INTERNSHIP, work_mode=None, available_immediately=True
    )
    await availability_rule_repository.create(
        db_session, opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE, available_immediately=True
    )
    service = CandidateAvailabilityService()

    results = await service.snapshot(db_session)

    assert len(results) == 2
    opportunity_types = {r.opportunity_type for r in results}
    assert opportunity_types == {OpportunityType.INTERNSHIP, OpportunityType.FULL_TIME}
