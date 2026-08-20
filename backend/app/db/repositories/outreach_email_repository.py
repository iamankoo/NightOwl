"""Data access for OutreachEmail. Not the generic CRUDRepository - history
needs newest-first ordering and OutreachComposer/send flows need targeted
lookups beyond plain list/get/create/update/delete.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outreach_email import OutreachEmail


async def list_all(db: AsyncSession) -> list[OutreachEmail]:
    result = await db.execute(select(OutreachEmail).order_by(OutreachEmail.created_at.desc()))
    return list(result.scalars().all())


async def get(db: AsyncSession, outreach_id: uuid.UUID) -> OutreachEmail | None:
    result = await db.execute(select(OutreachEmail).where(OutreachEmail.id == outreach_id))
    return result.scalar_one_or_none()


async def create(db: AsyncSession, **fields) -> OutreachEmail:
    obj = OutreachEmail(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: OutreachEmail, **fields) -> OutreachEmail:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj


async def delete(db: AsyncSession, obj: OutreachEmail) -> None:
    await db.delete(obj)
    await db.commit()
