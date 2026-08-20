"""Data access for the company-discovery cache (see app/models/company.py
and app/discovery/company_discovery_service.py)."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company


async def get_by_normalized_name(db: AsyncSession, normalized_name: str) -> Company | None:
    result = await db.execute(select(Company).where(Company.normalized_name == normalized_name))
    return result.scalar_one_or_none()


async def get(db: AsyncSession, company_id: uuid.UUID) -> Company | None:
    result = await db.execute(select(Company).where(Company.id == company_id))
    return result.scalar_one_or_none()


async def create(db: AsyncSession, **fields) -> Company:
    obj = Company(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: Company, **fields) -> Company:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj
