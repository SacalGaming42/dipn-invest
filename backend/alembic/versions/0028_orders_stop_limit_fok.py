"""add stop_limit and FOK order support

Revision ID: 0028
Revises: 0027
Create Date: 2026-05-19

Adds execution_type (market | limit | stop_limit) and stop_price to orders.
FOK (fill-or-kill) validity is enforced at API level; MySQL prod needs:
  ALTER TABLE orders MODIFY COLUMN validity ENUM('day','gtc','fok') NOT NULL DEFAULT 'day';
SQLite (test env) accepts any string value so tests run without the ALTER.
Rebased on top of #246 (mig 0024-0026) + #329 (mig 0027).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("execution_type", sa.String(20), nullable=False, server_default="limit"),
    )
    op.add_column(
        "orders",
        sa.Column("stop_price", sa.Numeric(14, 4), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("orders", "stop_price")
    op.drop_column("orders", "execution_type")
