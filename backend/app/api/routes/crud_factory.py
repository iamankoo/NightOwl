"""Builds a standard list/create/get/update/delete router for a simple
knowledge-base entity (education, experience, projects, skills,
certifications, achievements). Used instead of hand-writing the same five
endpoints seven times - see app/db/repositories/generic.py for the
matching rationale. Entities with real business logic (profile, resumes,
answer bank) keep their own dedicated route modules.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories.generic import CRUDRepository, ModelT
from app.db.session import get_db


def build_crud_router(
    *,
    prefix: str,
    tags: list[str],
    model: type[ModelT],
    create_schema: type[BaseModel],
    update_schema: type[BaseModel],
    read_schema: type[BaseModel],
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=tags)
    repo: CRUDRepository[ModelT] = CRUDRepository(model)

    async def _get_or_404(db: AsyncSession, item_id: uuid.UUID) -> ModelT:
        obj = await repo.get(db, item_id)
        if obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{model.__name__} {item_id} not found",
            )
        return obj

    @router.get("", response_model=list[read_schema])
    async def list_items(db: AsyncSession = Depends(get_db)):
        items = await repo.list_all(db)
        return [read_schema.model_validate(i) for i in items]

    @router.post("", response_model=read_schema, status_code=status.HTTP_201_CREATED)
    async def create_item(payload: create_schema, db: AsyncSession = Depends(get_db)):
        obj = await repo.create(db, **payload.model_dump())
        return read_schema.model_validate(obj)

    @router.get("/{item_id}", response_model=read_schema)
    async def get_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
        obj = await _get_or_404(db, item_id)
        return read_schema.model_validate(obj)

    @router.put("/{item_id}", response_model=read_schema)
    async def update_item(
        item_id: uuid.UUID, payload: update_schema, db: AsyncSession = Depends(get_db)
    ):
        obj = await _get_or_404(db, item_id)
        obj = await repo.update(db, obj, **payload.model_dump())
        return read_schema.model_validate(obj)

    @router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_item(item_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
        obj = await _get_or_404(db, item_id)
        await repo.delete(db, obj)

    return router
