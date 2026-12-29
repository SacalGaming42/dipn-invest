"""add stripe fields to subscriptions

Revision ID: 0017
Revises: 0016
Create Date: 2026-05-15

Adds stripe_customer_id, stripe_subscription_id, payment_failure_count to
the subscriptions table for Stripe billing integration (#205).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("stripe_customer_id", sa.String(64), nullable=True))
    op.add_column("subscriptions", sa.Column("stripe_subscription_id", sa.String(64), nullable=True))
    op.add_column("subscriptions", sa.Column("payment_failure_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("subscriptions", "payment_failure_count")
    op.drop_column("subscriptions", "stripe_subscription_id")
    op.drop_column("subscriptions", "stripe_customer_id")
