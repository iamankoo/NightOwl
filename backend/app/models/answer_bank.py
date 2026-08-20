"""Reusable application-question answers.

normalized_question is indexed so the Question Agent (a later phase) can
do a fast, deterministic database lookup before ever considering an
Ollama call - see the "Candidate Knowledge Base" priority order: database
and saved answers always come before the LLM.
"""
from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AnswerBankEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "answer_bank"

    # 500 chars (not 1000): with utf8mb4 (4 bytes/char) an indexed VARCHAR
    # must stay under MySQL's 3072-byte max key length, and 500 is already
    # generous for a saved application question.
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_question: Mapped[str] = mapped_column(
        String(500), nullable=False, index=True
    )
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
