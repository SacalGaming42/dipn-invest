"""add kyc_profiles table

Revision ID: 0011
Revises: 0010
Create Date: 2026-05-13

Issue: #16 (CNP / vârstă / județ în KYC flow)
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

_COUNTIES = [
    "AB", "AR", "AG", "BC", "BH", "BN", "BT", "BV", "BR", "BZ",
    "CS", "CL", "CJ", "CT", "CV", "DB", "DJ", "GL", "GR", "GJ",
    "HR", "HD", "IL", "IS", "IF", "MM", "MH", "MS", "NT", "OT",
    "PH", "SM", "SJ", "SB", "SV", "TR", "TM", "TL", "VS", "VL",
    "VN", "B",
]


def upgrade() -> None:
    op.create_table(
        "kyc_profiles",
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("cnp", sa.LargeBinary(255), nullable=False),
        sa.Column("birth_date", sa.Date, nullable=False),
        sa.Column(
            "county",
            sa.Enum(*_COUNTIES, name="county_enum"),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("kyc_profiles")
    op.execute("DROP TYPE IF EXISTS county_enum")
