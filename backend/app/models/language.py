from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Language(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "languages"

    language: Mapped[str] = mapped_column(String(100), nullable=False)
    # Free text (e.g. "Native", "Fluent", "Conversational", "Basic") -
    # deliberately not an enum, since forms phrase proficiency differently.
    proficiency: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reading: Mapped[str | None] = mapped_column(String(50), nullable=True)
    writing: Mapped[str | None] = mapped_column(String(50), nullable=True)
    speaking: Mapped[str | None] = mapped_column(String(50), nullable=True)
