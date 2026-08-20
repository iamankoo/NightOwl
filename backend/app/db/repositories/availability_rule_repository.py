"""Data access for CandidateAvailabilityRule. Not the generic
CRUDRepository (see generic.py's docstring for why that's reserved for
simple flat knowledge-base entities) - this has a real query need
(lookup by opportunity_type) beyond plain list/get/create/update/delete.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate_availability_rule import CandidateAvailabilityRule, OpportunityType


async def list_all(db: AsyncSession) -> list[CandidateAvailabilityRule]:
    result = await db.execute(
        select(CandidateAvailabilityRule).order_by(CandidateAvailabilityRule.created_at.asc())
    )
    return list(result.scalars().all())


async def list_for_opportunity(
    db: AsyncSession, opportunity_type: OpportunityType
) -> list[CandidateAvailabilityRule]:
    result = await db.execute(
        select(CandidateAvailabilityRule).where(
            CandidateAvailabilityRule.opportunity_type == opportunity_type
        )
    )
    return list(result.scalars().all())


async def get(db: AsyncSession, rule_id: uuid.UUID) -> CandidateAvailabilityRule | None:
    result = await db.execute(
        select(CandidateAvailabilityRule).where(CandidateAvailabilityRule.id == rule_id)
    )
    return result.scalar_one_or_none()


async def create(db: AsyncSession, **fields) -> CandidateAvailabilityRule:
    obj = CandidateAvailabilityRule(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: CandidateAvailabilityRule, **fields) -> CandidateAvailabilityRule:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj


async def delete(db: AsyncSession, obj: CandidateAvailabilityRule) -> None:
    await db.delete(obj)
    await db.commit()
