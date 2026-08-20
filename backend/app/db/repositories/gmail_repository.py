"""Data access for the (singleton) Gmail connection row - see
app/models/gmail_connection.py. Mirrors the CandidateProfile
get-or-create singleton pattern, since NightOwl is a local single-user
app with at most one Gmail connection.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gmail_connection import GmailConnection


async def get_connection(db: AsyncSession) -> GmailConnection | None:
    result = await db.execute(select(GmailConnection).limit(1))
    return result.scalar_one_or_none()


async def get_or_create_connection(db: AsyncSession) -> GmailConnection:
    connection = await get_connection(db)
    if connection is not None:
        return connection
    connection = GmailConnection()
    db.add(connection)
    await db.commit()
    await db.refresh(connection)
    return connection


async def save(db: AsyncSession, obj: GmailConnection, **fields) -> GmailConnection:
    for field, value in fields.items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return obj
