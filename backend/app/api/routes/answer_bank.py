"""Answer bank routes. Not built on the generic CRUD factory because
normalized_question is server-derived from question, never taken from the
client - see app/services/answer_bank_service.py."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.answer_bank import AnswerBankCreate, AnswerBankRead, AnswerBankUpdate
from app.services import answer_bank_service

router = APIRouter(prefix="/answer-bank", tags=["answer-bank"])


@router.get("", response_model=list[AnswerBankRead])
async def list_answers(db: AsyncSession = Depends(get_db)):
    answers = await answer_bank_service.list_answers(db)
    return [AnswerBankRead.model_validate(a) for a in answers]


@router.post("", response_model=AnswerBankRead, status_code=status.HTTP_201_CREATED)
async def create_answer(payload: AnswerBankCreate, db: AsyncSession = Depends(get_db)):
    answer = await answer_bank_service.create_answer(db, payload)
    return AnswerBankRead.model_validate(answer)


@router.get("/{answer_id}", response_model=AnswerBankRead)
async def get_answer(answer_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    answer = await answer_bank_service.get_answer(db, answer_id)
    if answer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Answer not found")
    return AnswerBankRead.model_validate(answer)


@router.put("/{answer_id}", response_model=AnswerBankRead)
async def update_answer(
    answer_id: uuid.UUID, payload: AnswerBankUpdate, db: AsyncSession = Depends(get_db)
):
    answer = await answer_bank_service.get_answer(db, answer_id)
    if answer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Answer not found")
    answer = await answer_bank_service.update_answer(db, answer, payload)
    return AnswerBankRead.model_validate(answer)


@router.delete("/{answer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_answer(answer_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    answer = await answer_bank_service.get_answer(db, answer_id)
    if answer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Answer not found")
    await answer_bank_service.delete_answer(db, answer)
