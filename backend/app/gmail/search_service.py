"""Builds a NARROW Gmail search from an active application's context and
runs it - never "download the entire mailbox" (see the Phase 6C spec's
"Gmail search service" and "Privacy" requirements). Only called while an
application is actively waiting for verification - see
app/gmail/application_verification_service.py.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.gmail.dto import GmailMessageSummary, GmailSearchQuery
from app.gmail.provider import GmailProvider


@dataclass
class SearchContext:
    company_name: str | None = None
    application_domain: str | None = None  # netloc of the application/job URL
    time_window_minutes: int = 30
    max_results: int = 10


_SUBJECT_KEYWORDS = ("verify", "verification", "confirm", "code", "otp")


def _guessed_senders(context: SearchContext) -> list[str]:
    if not context.application_domain:
        return []
    # A real email sender address never includes a port - strip one if
    # application_domain came from urlparse(...).netloc on a URL with a
    # non-default port (e.g. a local dev server).
    domain = context.application_domain.split(":")[0]
    return [f"no-reply@{domain}", f"noreply@{domain}", f"verify@{domain}", f"notifications@{domain}", domain]


def build_query(context: SearchContext, now: datetime) -> GmailSearchQuery:
    return GmailSearchQuery(
        sender_candidates=_guessed_senders(context),
        subject_keywords=list(_SUBJECT_KEYWORDS),
        domain=context.application_domain,
        received_after=now - timedelta(minutes=context.time_window_minutes),
        max_results=context.max_results,
    )


class GmailMessageSearchService:
    def __init__(self, provider: GmailProvider):
        self._provider = provider

    async def search(self, context: SearchContext, now: datetime | None = None) -> list[GmailMessageSummary]:
        now = now or datetime.utcnow()
        query = build_query(context, now)
        return await self._provider.search_messages(query)
