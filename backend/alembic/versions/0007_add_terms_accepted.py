"""add terms_accepted fields to users

Revision ID: 0007
Revises: 0006
Create Date: 2026-05-12

Issue: #74 (Legal disclaimer accepted at sign-up + shown in Settings)
"""
from __future__ import annotations

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_accepted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "terms_accepted")
