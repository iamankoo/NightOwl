"""Deterministic tests for app/browser/date_calculator.py - pure
date-arithmetic, no browser/DB/LLM involved."""
from datetime import date

from app.browser.date_calculator import (
    AvailabilitySettings,
    calculate_availability_date,
    format_for_input,
)


def test_notice_period_calendar_days():
    settings = AvailabilitySettings(notice_period_days=30, notice_period_unit="days")
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result == date(2026, 9, 16)


def test_notice_period_weeks_unit():
    settings = AvailabilitySettings(notice_period_days=2, notice_period_unit="weeks")
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result == date(2026, 8, 31)


def test_notice_period_months_unit_uses_30_day_approximation():
    settings = AvailabilitySettings(notice_period_days=1, notice_period_unit="months")
    result = calculate_availability_date(settings, reference_date=date(2026, 1, 1))
    assert result == date(2026, 1, 31)


def test_notice_period_defaults_to_days_when_unit_missing():
    settings = AvailabilitySettings(notice_period_days=10, notice_period_unit=None)
    result = calculate_availability_date(settings, reference_date=date(2026, 1, 1))
    assert result == date(2026, 1, 11)


def test_immediate_joiner_returns_reference_date():
    settings = AvailabilitySettings(immediate_joiner=True, notice_period_days=30)
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result == date(2026, 8, 17)


def test_explicit_earliest_joining_date_takes_priority_over_everything():
    settings = AvailabilitySettings(
        earliest_joining_date=date(2026, 10, 1), immediate_joiner=True, notice_period_days=5
    )
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result == date(2026, 10, 1)


def test_no_usable_settings_returns_none():
    settings = AvailabilitySettings()
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result is None


def test_unknown_notice_period_unit_returns_none():
    settings = AvailabilitySettings(notice_period_days=10, notice_period_unit="fortnights")
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17))
    assert result is None


def test_business_days_calculation_skips_weekends():
    # 2026-08-17 is a Monday; +5 business days should land on the
    # following Monday (skipping the intervening Saturday/Sunday).
    settings = AvailabilitySettings(notice_period_days=5, notice_period_unit="days")
    result = calculate_availability_date(settings, reference_date=date(2026, 8, 17), business_days=True)
    assert result == date(2026, 8, 24)
    assert result.weekday() == 0


def test_format_for_input_date():
    assert format_for_input(date(2026, 9, 16), "date_input") == "2026-09-16"


def test_format_for_input_month():
    assert format_for_input(date(2026, 9, 16), "month_input") == "2026-09"


def test_format_for_input_datetime_local_with_preferred_time():
    result = format_for_input(date(2026, 9, 16), "datetime_local_input", preferred_start_time="09:30")
    assert result == "2026-09-16T09:30"


def test_format_for_input_datetime_local_without_preferred_time_is_unresolved():
    # Never fabricate a time - no preferred_start_time on file means the
    # field must go to human review, not a guessed clock time.
    result = format_for_input(date(2026, 9, 16), "datetime_local_input")
    assert result is None


def test_format_for_input_unknown_type_is_unresolved():
    assert format_for_input(date(2026, 9, 16), "time_input") is None
