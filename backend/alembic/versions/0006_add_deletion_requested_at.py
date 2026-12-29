"""add deletion_requested_at to users

Revision ID: 0006
Revises: 0005
Create Date: 2026-05-11

Issue: #46 (GDPR right to be forgotten — delete account with 30-day cool-off)
"""
from __future__ import annotations

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "deletion_requested_at")
