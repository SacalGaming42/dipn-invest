"""add idempotency_key to orders

Revision ID: 0026
Revises: 0025
Create Date: 2026-05-19

Client-supplied UUID-v4 idempotency key per order (#204).
Composite unique constraint on (user_id, idempotency_key); NULL values are
excluded from uniqueness by SQL standard (NULL != NULL), so orders without
a key never conflict with each other.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("idempotency_key", sa.String(36), nullable=True))
    op.create_unique_constraint(
        "uq_orders_user_idempotency",
        "orders",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_orders_user_idempotency", "orders", type_="unique")
    op.drop_column("orders", "idempotency_key")
