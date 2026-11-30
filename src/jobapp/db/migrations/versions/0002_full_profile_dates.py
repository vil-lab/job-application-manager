"""allow full dates (YYYY-MM-DD) in profile start/end columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26 07:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = {
    "work_experience": (("start_month", False), ("end_month", True)),
    "project": (("start_month", True), ("end_month", True)),
    "education": (("start_month", True), ("end_month", True)),
}


def _resize(old: int, new: int) -> None:
    for table, columns in _COLUMNS.items():
        with op.batch_alter_table(table, schema=None) as batch_op:
            for name, nullable in columns:
                batch_op.alter_column(
                    name,
                    existing_type=sa.String(length=old),
                    type_=sa.String(length=new),
                    existing_nullable=nullable,
                )


def upgrade() -> None:
    _resize(7, 10)


def downgrade() -> None:
    # Full dates no longer fit: keep only the month.
    for table in _COLUMNS:
        for name in ("start_month", "end_month"):
            op.execute(sa.text(f"UPDATE {table} SET {name} = substr({name}, 1, 7)"))
    _resize(10, 7)
