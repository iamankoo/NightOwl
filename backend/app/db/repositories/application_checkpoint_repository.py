"""Data access for ApplicationCheckpoint - append-only, never updated or
deleted (see the model's module docstring).

create() deliberately does NOT commit (unlike every other repository in
this codebase) - JobProcessor writes a checkpoint at almost every step of
its pipeline, immediately followed by a job_queue_repository.save() call
that DOES commit (persisting the checkpoint and the state change
together, atomically). Committing independently here would repeatedly
expire the in-flight JobQueueItem instance JobProcessor is still working
with; that expire/implicit-refresh cycle, happening this frequently,
was found to trip a MissingGreenlet error in this project's SQLAlchemy/
asyncmy combination during a later query's autoflush. Every JobProcessor
code path always performs a save() shortly after a checkpoint (including
every exception-handling branch - see _pause/_fail), so a checkpoint is
never at risk of being silently dropped in practice.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application_checkpoint import ApplicationCheckpoint, CheckpointType


async def create(
    db: AsyncSession, queue_item_id: uuid.UUID, checkpoint_type: CheckpointType, detail: str | None = None
) -> ApplicationCheckpoint:
    obj = ApplicationCheckpoint(queue_item_id=queue_item_id, checkpoint_type=checkpoint_type, detail=detail)
    db.add(obj)
    await db.flush()
    return obj


async def list_for_queue_item(db: AsyncSession, queue_item_id: uuid.UUID) -> list[ApplicationCheckpoint]:
    result = await db.execute(
        select(ApplicationCheckpoint)
        .where(ApplicationCheckpoint.queue_item_id == queue_item_id)
        .order_by(ApplicationCheckpoint.created_at.asc())
    )
    return list(result.scalars().all())
