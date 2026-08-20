from sqlalchemy import JSON, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class OpenSourceContribution(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "open_source_contributions"

    project_name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    pull_requests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    issues: Mapped[int | None] = mapped_column(Integer, nullable=True)
    technologies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
