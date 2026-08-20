"""Deterministic availability-date arithmetic - the only place NightOwl
ever computes a "when can you start / expected joining date" answer. Pure
functions, no I/O, no LLM: given a reference date and the candidate's
structured availability settings (CandidateProfile.immediate_joiner /
earliest_joining_date / notice_period_days / notice_period_unit), it
either returns an exact date or returns None - callers (field_mapper.py)
must send an unresolved result to human review, never invent a date.
"""
from dataclasses import dataclass
from datetime import date, timedelta

_DAYS_PER_UNIT = {"days": 1, "weeks": 7, "months": 30}


@dataclass(frozen=True)
class AvailabilitySettings:
    """A read-only view of the candidate-profile fields the calculator
    needs, so this module has no dependency on the ORM model."""

    immediate_joiner: bool | None = None
    earliest_joining_date: date | None = None
    notice_period_days: int | None = None
    notice_period_unit: str | None = None  # "days" | "weeks" | "months"
    # Only used for datetime-local fields - "HH:MM", 24h. Never
    # fabricated: a datetime-local field with no preferred_start_time on
    # file is unresolved (see format_for_input), not defaulted.
    preferred_start_time: str | None = None


def _add_calendar_days(start: date, days: int) -> date:
    return start + timedelta(days=days)


def _add_business_days(start: date, days: int) -> date:
    current = start
    remaining = days
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:  # Monday=0 ... Friday=4
            remaining -= 1
    return current


def calculate_availability_date(
    settings: AvailabilitySettings,
    reference_date: date,
    *,
    business_days: bool = False,
) -> date | None:
    """Returns the candidate's calculated availability date, or None if
    there isn't enough structured information to compute one - the caller
    must route that to human review rather than guess.

    Priority (most to least explicit, first match wins):
      1. An explicitly stored earliest_joining_date - used as-is.
      2. immediate_joiner=True - reference_date itself.
      3. notice_period_days (+ unit) - reference_date + that many days
         (or business days, if requested).
      4. Nothing usable on file - None.
    """
    if settings.earliest_joining_date is not None:
        return settings.earliest_joining_date

    if settings.immediate_joiner is True:
        return reference_date

    if settings.notice_period_days is not None and settings.notice_period_days >= 0:
        unit = settings.notice_period_unit or "days"
        multiplier = _DAYS_PER_UNIT.get(unit)
        if multiplier is None:
            return None
        total_days = settings.notice_period_days * multiplier
        if business_days:
            return _add_business_days(reference_date, total_days)
        return _add_calendar_days(reference_date, total_days)

    return None


def format_for_input(value: date, element_type: str, preferred_start_time: str | None = None) -> str | None:
    """Formats a computed date for the given HTML input type. Returns
    None when this module cannot represent the value for that type - a
    datetime-local field with no preferred_start_time on file returns
    None (unresolved -> human review) rather than fabricating a time;
    callers must never substitute a default clock time here."""
    if element_type in ("date_input", "date"):
        return value.isoformat()  # YYYY-MM-DD
    if element_type in ("datetime_local_input", "datetime-local"):
        if not preferred_start_time:
            return None
        return f"{value.isoformat()}T{preferred_start_time}"
    if element_type in ("month_input", "month"):
        return value.strftime("%Y-%m")
    return None
