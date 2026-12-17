"""initial schema

Revision ID: 0001
Revises:
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).with_name("0001_initial.sql").read_text(encoding="utf-8")
    # exec_driver_sql sends the script as-is (no bind-parameter parsing).
    op.get_bind().exec_driver_sql(sql)


def downgrade() -> None:
    raise NotImplementedError("0001 is irreversible by design; recreate the database instead.")
