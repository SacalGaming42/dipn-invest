"""add kyc auto-review tracking columns on users

Revision ID: 0014
Revises: 0013
Create Date: 2026-05-14

Adds columns to record the automated KYC review outcome separately from the
final kyc_status. Lets us audit when the auto pipeline decided vs when an
admin overrode it.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("kyc_auto_review_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("kyc_auto_review_decision", sa.String(20), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("kyc_auto_review_cnp_score", sa.Float, nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("kyc_auto_review_face_score", sa.Float, nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("kyc_auto_review_details", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "kyc_auto_review_details")
    op.drop_column("users", "kyc_auto_review_face_score")
    op.drop_column("users", "kyc_auto_review_cnp_score")
    op.drop_column("users", "kyc_auto_review_decision")
    op.drop_column("users", "kyc_auto_review_at")
