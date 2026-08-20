"""Orchestrates one application's email-verification wait: bounded Gmail
polling, relevance ranking, OTP/link extraction, staleness/duplicate
protection - the single place BrowserService/JobProcessor go through for
this (see the Phase 6C spec: "Do NOT put this logic directly into
BrowserService"). Deterministic throughout - no ChatGPT/Ollama call ever
happens here.
"""
import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import Settings
from app.gmail.exceptions import GmailError
from app.gmail.provider import GmailProvider
from app.gmail.relevance import (
    ScoredMessage,
    VerificationContext,
    rank_messages,
    select_best,
)
from app.gmail.search_service import GmailMessageSearchService, SearchContext
from app.gmail.verification_detector import (
    extract_expiry_minutes,
    extract_otp,
    extract_verification_links,
)
from app.models.job_queue_item import EmailVerificationStatus


@dataclass
class EmailVerificationResult:
    status: EmailVerificationStatus
    message_id: str | None = None
    otp: str | None = None
    verification_link: str | None = None
    reason: str | None = None


class ApplicationEmailVerificationService:
    def __init__(
        self,
        provider: GmailProvider,
        settings: Settings,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ):
        self._provider = provider
        self._search = GmailMessageSearchService(provider)
        self._settings = settings
        self._sleep = sleep_fn
        self._clock = clock_fn

    async def verify(
        self,
        context: VerificationContext,
        already_processed_message_id: str | None = None,
    ) -> EmailVerificationResult:
        search_context = SearchContext(
            company_name=context.company_name,
            application_domain=context.application_domain,
            time_window_minutes=self._settings.gmail_max_message_age_minutes,
        )
        deadline = self._clock() + self._settings.gmail_max_wait_seconds

        while True:
            try:
                messages = await self._search.search(search_context, now=datetime.utcnow())
                ranked = rank_messages(messages, context, now=datetime.utcnow())
                result = await self._evaluate(ranked, already_processed_message_id, context.application_domain)
            except GmailError as exc:
                # Disconnected/expired-auth/unavailable - never guess,
                # never retry a broken connection in a tight loop; surface
                # immediately for human review (see the Phase 6C spec's
                # "Human review" requirements).
                return EmailVerificationResult(
                    status=EmailVerificationStatus.EMAIL_VERIFICATION_FAILED,
                    reason=f"Gmail is unavailable: {exc}",
                )
            if result is not None:
                return result

            if self._clock() >= deadline:
                return EmailVerificationResult(
                    status=EmailVerificationStatus.EMAIL_VERIFICATION_FAILED,
                    reason=(
                        f"No verification email arrived within {self._settings.gmail_max_wait_seconds:.0f}s - "
                        "please check your email and continue manually."
                    ),
                )
            await self._sleep(self._settings.gmail_poll_interval_seconds)

    async def _evaluate(
        self,
        ranked: list[ScoredMessage],
        already_processed_message_id: str | None,
        application_domain: str | None = None,
    ) -> EmailVerificationResult | None:
        best = select_best(ranked)
        if best is None:
            return None  # nothing confident yet - keep polling until timeout

        message = best.message
        if message.message_id == already_processed_message_id:
            # Already considered this exact message on a prior attempt
            # (see the Phase 6C spec's duplicate-message-protection
            # requirement) - never reprocess it; keep waiting for a NEWER
            # one instead.
            return None

        if self._is_stale(message.received_at):
            return None

        full = await self._provider.get_message(message.message_id)
        sender_domain = message.sender.split("@")[-1].rstrip(">").lower() if "@" in message.sender else None

        otp = extract_otp(full.body_text)
        if otp is not None:
            expiry_minutes = extract_expiry_minutes(full.body_text)
            if expiry_minutes is not None:
                age_minutes = (datetime.utcnow() - message.received_at).total_seconds() / 60.0
                if age_minutes > expiry_minutes:
                    return EmailVerificationResult(
                        status=EmailVerificationStatus.EMAIL_VERIFICATION_FAILED,
                        message_id=message.message_id,
                        reason="The verification code's own stated expiration time has already passed.",
                    )
            return EmailVerificationResult(
                status=EmailVerificationStatus.EMAIL_OTP_REQUIRED,
                message_id=message.message_id,
                otp=otp,
            )

        links = extract_verification_links(full.body_text, sender_domain, application_domain)
        if links:
            return EmailVerificationResult(
                status=EmailVerificationStatus.EMAIL_LINK_REQUIRED,
                message_id=message.message_id,
                verification_link=links[0].url,
            )

        return EmailVerificationResult(
            status=EmailVerificationStatus.EMAIL_VERIFICATION_FAILED,
            message_id=message.message_id,
            reason="Found a plausible verification email but could not confidently extract an OTP or link from it.",
        )

    def _is_stale(self, received_at: datetime) -> bool:
        max_age = timedelta(minutes=self._settings.gmail_max_message_age_minutes)
        return datetime.utcnow() - received_at > max_age
