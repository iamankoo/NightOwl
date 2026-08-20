"""Reusable application-question answers.

find_by_normalized_question is the deterministic, no-LLM lookup a future
Question Agent should always try first (see the Candidate Knowledge Base
priority order: database and saved answers before ever calling Ollama).
It's an exact match on a normalized question string - no fuzzy/semantic
matching - so it's fast and predictable; fuzzier matching, if ever needed,
belongs in that later agent, not here.
"""
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories.generic import CRUDRepository
from app.models.answer_bank import AnswerBankEntry
from app.schemas.answer_bank import AnswerBankCreate, AnswerBankUpdate

_repo = CRUDRepository(AnswerBankEntry)

_PUNCTUATION_RE = re.compile(r"[^\w\s]")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_question(question: str) -> str:
    text = question.strip().lower()
    text = _PUNCTUATION_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text)
    return text.strip()


async def list_answers(db: AsyncSession) -> list[AnswerBankEntry]:
    return await _repo.list_all(db)


async def get_answer(db: AsyncSession, answer_id: uuid.UUID) -> AnswerBankEntry | None:
    return await _repo.get(db, answer_id)


async def create_answer(db: AsyncSession, payload: AnswerBankCreate) -> AnswerBankEntry:
    return await _repo.create(
        db,
        question=payload.question,
        normalized_question=normalize_question(payload.question),
        answer=payload.answer,
        category=payload.category,
        tags=payload.tags,
    )


async def update_answer(
    db: AsyncSession, obj: AnswerBankEntry, payload: AnswerBankUpdate
) -> AnswerBankEntry:
    return await _repo.update(
        db,
        obj,
        question=payload.question,
        normalized_question=normalize_question(payload.question),
        answer=payload.answer,
        category=payload.category,
        tags=payload.tags,
    )


async def delete_answer(db: AsyncSession, obj: AnswerBankEntry) -> None:
    await _repo.delete(db, obj)


async def find_by_normalized_question(
    db: AsyncSession, question: str
) -> AnswerBankEntry | None:
    normalized = normalize_question(question)
    result = await db.execute(
        select(AnswerBankEntry).where(
            AnswerBankEntry.normalized_question == normalized
        )
    )
    return result.scalar_one_or_none()
