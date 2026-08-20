"""Data access for ApplicationNotification. Not the generic CRUDRepository
- notification lookup is always scoped by (queue_item_id, channel,
notification_type), never a bare id-only get for the duplicate-protection
check.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application_notification import ApplicationNotification, NotificationChannel, NotificationType


async def get_by_queue_item(
    db: AsyncSession,
    queue_item_id: uuid.UUID,
    channel: NotificationChannel,
    notification_type: NotificationType,
) -> ApplicationNotification | None:
    result = await db.execute(
        select(ApplicationNotification)
        .where(ApplicationNotification.queue_item_id == queue_item_id)
        .where(ApplicationNotification.channel == channel)
        .where(ApplicationNotification.notification_type == notification_type)
    )
    return result.scalar_one_or_none()


async def get(db: AsyncSession, notification_id: uuid.UUID) -> ApplicationNotification | None:
    result = await db.execute(
        select(ApplicationNotification).where(ApplicationNotification.id == notification_id)
    )
    return result.scalar_one_or_none()


async def list_all(db: AsyncSession) -> list[ApplicationNotification]:
    result = await db.execute(
        select(ApplicationNotification).order_by(ApplicationNotification.created_at.desc())
    )
    return list(result.scalars().all())


async def create(db: AsyncSession, **fields) -> ApplicationNotification:
    obj = ApplicationNotification(**fields)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def save(db: AsyncSession, obj: ApplicationNotification, **fields) -> ApplicationNotification:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj
