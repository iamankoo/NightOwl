"""Generic CRUD data access for simple, flat knowledge-base entities
(education, experience, projects, skills, certifications, achievements,
answer bank) - each is a plain id/created_at/updated_at + a handful of
scalar fields, with no special query needs beyond list/get/create/update/
delete. Writing one generic repository here (used seven times) instead of
seven near-identical files keeps those seven implementations from quietly
drifting apart.

Entities with real business logic (profile singleton semantics, resume
storage+parsing) keep their own dedicated repository/service, as in
Phase 2 - this is deliberately not used for those.
"""
import uuid
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class CRUDRepository(Generic[ModelT]):
    def __init__(self, model: type[ModelT]):
        self.model = model

    async def list_all(self, db: AsyncSession) -> list[ModelT]:
        result = await db.execute(
            select(self.model).order_by(self.model.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, db: AsyncSession, item_id: uuid.UUID) -> ModelT | None:
        result = await db.execute(select(self.model).where(self.model.id == item_id))
        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, **fields) -> ModelT:
        obj = self.model(**fields)
        db.add(obj)
        await db.commit()
        await db.refresh(obj)
        return obj

    async def update(self, db: AsyncSession, obj: ModelT, **fields) -> ModelT:
        for field, value in fields.items():
            setattr(obj, field, value)
        await db.commit()
        await db.refresh(obj)
        return obj

    async def delete(self, db: AsyncSession, obj: ModelT) -> None:
        await db.delete(obj)
        await db.commit()
