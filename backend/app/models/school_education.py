"""School-level (Class 10 / Class 12 or equivalent) education - a separate,
simpler entity from EducationEntry (degree-level), since real application
forms consistently ask about these separately and the shape differs
(board, class level, no specialization/degree)."""
from sqlalchemy import Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class SchoolEducation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "school_education"

    school: Mapped[str] = mapped_column(String(255), nullable=False)
    board: Mapped[str | None] = mapped_column(String(255), nullable=True)
    class_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    passing_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
