from datetime import date

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Achievement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "achievements"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Free text, only ever populated from what the candidate actually
    # entered - never inferred or estimated. "Never invent metrics."
    metrics: Mapped[str | None] = mapped_column(String(500), nullable=True)
    achieved_date: Mapped[date | None] = mapped_column(Date, nullable=True)
