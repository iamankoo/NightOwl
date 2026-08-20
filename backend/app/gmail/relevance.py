"""Ranks candidate Gmail messages for a specific application's
verification wait - NightOwl must never just grab the newest message in
the mailbox (see the Phase 6C spec's "Email relevance" requirement).
Purely deterministic: sender/domain match, company-name match,
verification keywords, and recency - no AI involved.
"""
import re
from dataclasses import dataclass
from datetime import datetime

from app.gmail.dto import GmailMessageSummary
from app.gmail.verification_detector import is_verification_email, normalize

# A candidate below this combined score is never auto-selected, even if
# it's the only one - falls through to human review instead.
MIN_CONFIDENCE = 0.5
# If the top two candidates' scores are within this margin, identity is
# ambiguous even though both individually look plausible.
AMBIGUOUS_MARGIN = 0.15


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


@dataclass
class VerificationContext:
    company_name: str | None = None
    role_title: str | None = None
    application_domain: str | None = None  # netloc of the application URL


@dataclass
class ScoredMessage:
    message: GmailMessageSummary
    score: float


def sender_domain(sender: str) -> str | None:
    match = re.search(r"@([\w.-]+)", sender)
    return match.group(1).lower() if match else None


def score_message(message: GmailMessageSummary, context: VerificationContext, now: datetime) -> float:
    """Content-based confidence only (sender/company/keyword/subject
    match) - deliberately EXCLUDES recency, which is instead used as an
    explicit tiebreaker in select_best() (see its docstring for why: two
    near-duplicate emails from the same sender - e.g. an old code
    superseded by a new one - must prefer the newest, per the Phase 6C
    spec, rather than being folded into one continuous score where a
    small recency delta could tip an otherwise-ambiguous pair over the
    confidence bar for the wrong reason)."""
    score = 0.0

    domain = sender_domain(message.sender)
    # application_domain comes from urlparse(...).netloc and may include
    # a port (e.g. a local dev server, or any real site on a non-default
    # port) - a real email sender address never does, so the port is
    # stripped before comparing.
    application_host = context.application_domain.split(":")[0].lower() if context.application_domain else None
    if application_host and domain and application_host in domain:
        score += 0.35

    if context.company_name:
        slug = _slugify(context.company_name)
        haystack = _slugify(message.sender + " " + message.subject)
        if slug and slug in haystack:
            score += 0.25

    if is_verification_email(message.subject, message.snippet):
        score += 0.3

    subject_norm = normalize(message.subject)
    role_or_company_in_subject = (context.role_title and _slugify(context.role_title) in _slugify(subject_norm)) or (
        context.company_name and _slugify(context.company_name) in _slugify(subject_norm)
    )
    if role_or_company_in_subject:
        score += 0.1

    return round(min(score, 1.0), 3)


def rank_messages(
    messages: list[GmailMessageSummary], context: VerificationContext, now: datetime
) -> list[ScoredMessage]:
    """Only messages that at least look like a verification email at all
    are scored - an unrelated message never gets ranked in, no matter how
    recent. `now` is accepted for API symmetry with score_message's
    signature (recency is handled separately - see select_best)."""
    relevant = [m for m in messages if is_verification_email(m.subject, m.snippet)]
    scored = [ScoredMessage(message=m, score=score_message(m, context, now)) for m in relevant]
    scored.sort(key=lambda s: (s.score, s.message.received_at), reverse=True)
    return scored


def select_best(scored: list[ScoredMessage]) -> ScoredMessage | None:
    """Returns the single confidently-best candidate, or None if nothing
    clears the confidence bar - both cases mean "human review", never a
    guess. When multiple candidates are tied on content confidence: if
    they're all from the same sender domain (the "old code superseded by
    a new code" case - see the Phase 6C spec's "multiple verification
    emails" example), the newest one wins; otherwise (genuinely different
    senders scoring similarly) it's real ambiguity, not a guess."""
    if not scored:
        return None
    best = scored[0]
    if best.score < MIN_CONFIDENCE:
        return None

    tied = [s for s in scored if (best.score - s.score) < AMBIGUOUS_MARGIN]
    if len(tied) == 1:
        return best

    domains = {sender_domain(s.message.sender) for s in tied}
    timestamps = {s.message.received_at for s in tied}
    # Same sender AND genuinely different timestamps is what
    # distinguishes "an old code superseded by a new one" from two
    # different same-timestamp emails that merely share a sender - only
    # the former is safe to resolve by recency alone.
    if len(domains) == 1 and len(timestamps) > 1:
        return max(tied, key=lambda s: s.message.received_at)
    return None
