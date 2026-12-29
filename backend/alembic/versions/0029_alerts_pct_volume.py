"""widen price_alerts.direction to fit 'either'

Revision ID: 0029
Revises: 0028
Create Date: 2026-05-28

Issue #263: new alert types (pct_move, volume_spike) introduce direction
values 'up' / 'down' / 'either'. The original String(5) column won't fit
'either' (6 chars). Widens to String(8).

alert_type column is already String(20) so no change needed for the new
type values 'pct_move' and 'volume_spike'.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "price_alerts",
        "direction",
        existing_type=sa.String(length=5),
        type_=sa.String(length=8),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "price_alerts",
        "direction",
        existing_type=sa.String(length=8),
        type_=sa.String(length=5),
        existing_nullable=False,
    )
