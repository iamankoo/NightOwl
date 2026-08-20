"""Declarative base for all ORM models.

Domain models are added starting in Phase 2. Alembic's env.py imports
this Base so `target_metadata` picks up models as they're added.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
