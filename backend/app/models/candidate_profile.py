"""Candidate profile ORM model.

This is a local, single-user application, so exactly one candidate profile
row is expected to exist at a time (created lazily on first read/write by
the profile service). The model itself does not enforce singleton-ness -
that is a service-level concern - so this can be extended to multiple
profiles later without a schema change.

Education, work/internship experience, projects, skills, and the other
repeatable knowledge-base entities are NOT on this model - they're
independently CRUD-able (a candidate can have many of each) via their own
tables. This model holds only genuinely singular data: personal details,
address, links, preferences, compensation expectations, and career goals -
each a legitimate 1:1 scalar attribute, not a JSON dump of the whole
knowledge base.

gender and nationality are optional and are never inferred anywhere in
this codebase - they're stored only if the candidate explicitly provides
them (see "Do not infer sensitive information" in the Phase 4 spec).
"""
from datetime import date

from sqlalchemy import JSON, Boolean, Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class CandidateProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidate_profiles"

    # Personal
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    middle_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    preferred_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Voluntary/optional, never inferred - see module docstring.
    gender: Mapped[str | None] = mapped_column(String(100), nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Address / location
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    permanent_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Links
    github: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin: Mapped[str | None] = mapped_column(String(255), nullable=True)
    portfolio: Mapped[str | None] = mapped_column(String(255), nullable=True)
    leetcode: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hackerrank: Mapped[str | None] = mapped_column(String(255), nullable=True)
    kaggle: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Preferences
    preferred_roles: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    preferred_locations: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    remote_preference: Mapped[str | None] = mapped_column(String(20), nullable=True)
    relocation_preference: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    work_authorization: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Availability
    availability: Mapped[str | None] = mapped_column(String(255), nullable=True)
    earliest_joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notice_period: Mapped[str | None] = mapped_column(String(100), nullable=True)
    preferred_duration: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Structured availability settings (Phase 5.5) - feed
    # app/browser/date_calculator.py so a "When can you start?" /
    # "Expected joining date" form field can be answered deterministically
    # instead of guessed. `notice_period` above stays free text (as
    # originally entered/displayed); these are the machine-usable values.
    notice_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notice_period_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)  # days | weeks | months
    immediate_joiner: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # "HH:MM", 24h - only used for datetime-local application fields; see
    # date_calculator.format_for_input's "never fabricate a time" rule.
    preferred_start_time: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Compensation - free text (not a constrained numeric type): currency,
    # format, and precision vary too much across candidates/regions to
    # usefully constrain, and this must never be invented or inferred.
    expected_salary: Mapped[str | None] = mapped_column(String(100), nullable=True)
    expected_stipend: Mapped[str | None] = mapped_column(String(100), nullable=True)
    current_compensation: Mapped[str | None] = mapped_column(String(100), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    salary_flexible: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # Career goals
    short_term_goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    long_term_goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_career_paths: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    areas_of_interest: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
