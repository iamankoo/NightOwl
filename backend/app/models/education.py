"""A single higher-education record (degree-level). Candidates can have
more than one (degree in progress, completed degree, prior degree, etc.),
so this is its own repeatable table rather than scalar fields on
CandidateProfile. Class 10/12 (school-level) education is a separate,
simpler entity - see school_education.py - since it has a different shape
(board, class, no specialization) and real application forms ask about it
separately from university education.

cgpa, gpa, and percentage are three distinct nullable fields, not one
field that gets converted between scales - a candidate's grading system
must be preserved exactly as they entered it, never assumed equivalent to
another scale (e.g. CGPA-out-of-10 is not simply "CGPA * 10 = percentage").
"""
from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class EducationEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "education_entries"

    institution: Mapped[str] = mapped_column(String(255), nullable=False)
    degree: Mapped[str | None] = mapped_column(String(255), nullable=True)
    specialization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    achievements: Mapped[str | None] = mapped_column(Text, nullable=True)
    coursework: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
