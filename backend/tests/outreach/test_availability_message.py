from datetime import date

from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.outreach.availability_message import AvailabilityMessageGenerator
from app.outreach.availability_service import AvailabilityResult


def _result(**overrides) -> AvailabilityResult:
    defaults = dict(
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.REMOTE,
        available=True,
        availability_date=None,
        reason="",
        human_review_required=False,
        source="rule",
    )
    defaults.update(overrides)
    return AvailabilityResult(**defaults)


def test_internship_immediate_message():
    generator = AvailabilityMessageGenerator()
    result = _result(opportunity_type=OpportunityType.INTERNSHIP, work_mode=WorkMode.UNSPECIFIED, available=True)

    message = generator.generate(result)

    assert message == "I am available to start an internship immediately."


def test_full_time_remote_immediate_message():
    generator = AvailabilityMessageGenerator()
    result = _result(opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE, available=True)

    message = generator.generate(result)

    assert "remote" in message.lower()
    assert "immediately" in message.lower()


def test_full_time_on_site_future_date_message():
    generator = AvailabilityMessageGenerator()
    result = _result(
        opportunity_type=OpportunityType.FULL_TIME,
        work_mode=WorkMode.ON_SITE,
        available=False,
        availability_date=date(2026, 12, 15),
    )

    message = generator.generate(result)

    assert "December 15, 2026" in message
    assert "on-site" in message.lower()


def test_human_review_required_never_fabricates_a_sentence():
    generator = AvailabilityMessageGenerator()
    result = _result(available=False, availability_date=None, human_review_required=True)

    message = generator.generate(result)

    assert message == ""


def test_message_never_hardcodes_a_date_string_elsewhere_in_module():
    import inspect

    source = inspect.getsource(AvailabilityMessageGenerator)
    assert "December 15" not in source
    assert "2026" not in source
