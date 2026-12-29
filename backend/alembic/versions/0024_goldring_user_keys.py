"""add goldring encrypted key columns to users

Revision ID: 0024
Revises: 0023
Create Date: 2026-05-19

Nullable per-user GoldRing key storage (#204).
Launch uses app-global GOLDRING_API_KEY env var; these columns are
infrastructure for the post-MVP per-user flow and will be NULL for all
existing users.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("goldring_api_key_enc", sa.LargeBinary, nullable=True))
    op.add_column("users", sa.Column("goldring_api_secret_enc", sa.LargeBinary, nullable=True))


def downgrade() -> None:
    op.drop_column("users", "goldring_api_secret_enc")
    op.drop_column("users", "goldring_api_key_enc")
