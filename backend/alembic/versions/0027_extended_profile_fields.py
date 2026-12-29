"""add extended profile fields to users

Revision ID: 0027
Revises: 0026
Create Date: 2026-05-19

Phone, birth_date, gender, profile_photo_url — issue #264.
All nullable so existing rows are unaffected.
Rebased on top of #246 (GoldRing E2E, mig 0024-0026).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("birth_date", sa.Date(), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "gender",
            sa.Enum("male", "female", "other", name="gender_enum"),
            nullable=True,
        ),
    )
    op.add_column("users", sa.Column("profile_photo_url", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "profile_photo_url")
    op.drop_column("users", "gender")
    op.drop_column("users", "birth_date")
    op.drop_column("users", "phone")
    op.execute("DROP TYPE IF EXISTS gender_enum")
