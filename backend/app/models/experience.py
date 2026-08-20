"""Work/internship history. Internships and full-time roles share the same
shape, so they're one table distinguished by experience_type rather than
two near-duplicate tables - the API still exposes them as logically
separate "Internships" and "Work Experience" sections via query filtering.
"""
import enum

from sqlalchemy import Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ExperienceType(str, enum.Enum):
    INTERNSHIP = "internship"
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    FREELANCE = "freelance"
    OTHER = "other"


class ExperienceEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "experience_entries"

    experience_type: Mapped[ExperienceType] = mapped_column(
        Enum(
            ExperienceType,
            name="experience_type",
            native_enum=False,
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
        ),
        nullable=False,
        default=ExperienceType.FULL_TIME,
    )
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
