"""Tests that Gmail search stays narrow - never "download the entire
mailbox"."""
from datetime import datetime, timedelta

from app.gmail.search_service import (
    GmailMessageSearchService,
    SearchContext,
    build_query,
)
from tests.gmail.conftest import FakeGmailProvider, make_message


def test_build_query_is_narrow_and_time_bounded():
    now = datetime(2026, 1, 1, 12, 0, 0)
    context = SearchContext(company_name="Acme", application_domain="acmerobotics.com", time_window_minutes=10)
    query = build_query(context, now)

    assert query.domain == "acmerobotics.com"
    assert query.received_after == now - timedelta(minutes=10)
    assert any("acmerobotics.com" in s for s in query.sender_candidates)
    assert query.subject_keywords  # narrow keyword set, not a blank/catch-all query


async def test_search_delegates_to_provider_with_bounded_query(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message("m1", "no-reply@acmerobotics.com", "Verify your email", "code: 111222", now)
    )
    fake_gmail_provider.add(
        # Outside the time window - a real Gmail `after:` search would
        # exclude this, and so does the fake's filtering.
        make_message("old", "no-reply@acmerobotics.com", "Verify your email", "code: 999888", now - timedelta(days=5))
    )

    service = GmailMessageSearchService(fake_gmail_provider)
    context = SearchContext(company_name="Acme Robotics", application_domain="acmerobotics.com", time_window_minutes=30)
    results = await service.search(context, now=now)

    assert fake_gmail_provider.search_call_count == 1
    assert [r.message_id for r in results] == ["m1"]
