"""add account_type to users

Revision ID: 0010
Revises: 0009
Create Date: 2026-05-13

Issue: #15 (tip cont la înregistrare — PF / PJ / agenție)
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "account_type",
            sa.Enum("individual", "company", "agency", name="account_type_enum"),
            nullable=False,
            server_default="individual",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "account_type")
    op.execute("DROP TYPE IF EXISTS account_type_enum")
