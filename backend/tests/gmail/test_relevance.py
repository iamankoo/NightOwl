"""Pure-function tests for message relevance ranking - NightOwl must
never just grab the newest email in the mailbox."""
from datetime import datetime, timedelta

from app.gmail.dto import GmailMessageSummary
from app.gmail.relevance import VerificationContext, rank_messages, select_best


def _message(message_id, sender, subject, received_at, snippet="Your verification code is 123456."):
    return GmailMessageSummary(
        message_id=message_id, thread_id=message_id, sender=sender, subject=subject, snippet=snippet,
        received_at=received_at,
    )


def test_unrelated_email_is_never_ranked_in():
    now = datetime.utcnow()
    messages = [_message("m1", "friend@gmail.com", "Lunch tomorrow?", now, snippet="Are you free at noon?")]
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")
    scored = rank_messages(messages, context, now)
    assert scored == []
    assert select_best(scored) is None


def test_confidently_selects_a_strong_sender_and_company_match():
    now = datetime.utcnow()
    messages = [
        _message("m1", "no-reply@acmerobotics.com", "Verify your email for Acme Robotics", now - timedelta(minutes=2)),
    ]
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")
    scored = rank_messages(messages, context, now)
    best = select_best(scored)
    assert best is not None
    assert best.message.message_id == "m1"


def test_ambiguous_when_two_candidates_score_similarly():
    now = datetime.utcnow()
    messages = [
        _message("m1", "no-reply@acmerobotics.com", "Verify your email", now - timedelta(minutes=1)),
        _message("m2", "no-reply@acmerobotics.com", "Confirm your email", now - timedelta(minutes=1)),
    ]
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")
    scored = rank_messages(messages, context, now)
    assert select_best(scored) is None


def test_prefers_newest_strongly_relevant_email_over_an_older_one():
    now = datetime.utcnow()
    messages = [
        _message("old", "no-reply@acmerobotics.com", "Verify your email for Acme Robotics", now - timedelta(minutes=20)),
        _message("new", "no-reply@acmerobotics.com", "Verify your email for Acme Robotics", now - timedelta(minutes=1)),
    ]
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")
    scored = rank_messages(messages, context, now)
    best = select_best(scored)
    assert best is not None
    assert best.message.message_id == "new"


def test_low_confidence_single_candidate_falls_to_human_review():
    now = datetime.utcnow()
    # Verification-phrase match only - no sender/company/domain match at
    # all, and old enough to lose recency credit.
    messages = [_message("m1", "someone@unrelated.example", "Security code inside", now - timedelta(hours=2))]
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")
    scored = rank_messages(messages, context, now)
    assert select_best(scored) is None
