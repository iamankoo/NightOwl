from datetime import date

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ResearchPublication(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "research_publications"

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    # Free text (e.g. "paper", "conference talk", "technical blog post") -
    # deliberately not an enum, since publication types vary too widely to
    # usefully constrain.
    publication_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
