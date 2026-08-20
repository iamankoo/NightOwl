"""fix job_queue_items.sequence to actually AUTO_INCREMENT

MySQL doesn't reliably carry AUTO_INCREMENT through a generic
op.add_column() for a non-primary-key column (confirmed via SHOW COLUMNS
after the previous migration: Extra was empty) - this explicitly MODIFYs
the column with a raw ALTER, which is the reliable way to set it on
MySQL for an already-created, already-keyed column.

Revision ID: 5f2a1c9d7e3b
Revises: 1b5e78d9ab9e
Create Date: 2026-08-17 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '5f2a1c9d7e3b'
down_revision: Union[str, None] = '1b5e78d9ab9e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE job_queue_items MODIFY COLUMN sequence BIGINT NOT NULL AUTO_INCREMENT")


def downgrade() -> None:
    op.execute("ALTER TABLE job_queue_items MODIFY COLUMN sequence BIGINT NOT NULL")
