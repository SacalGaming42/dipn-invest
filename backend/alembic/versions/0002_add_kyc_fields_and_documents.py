"""add kyc fields to users and kyc_documents table

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add KYC tracking fields to users
    op.add_column("users", sa.Column("kyc_submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("kyc_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("kyc_rejection_reason", sa.String(512), nullable=True))

    # Create kyc_documents table
    op.create_table(
        "kyc_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "document_type",
            sa.Enum("identity_card", "passport", "selfie", "proof_of_address", name="kyc_doc_type_enum"),
            nullable=False,
        ),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_path", sa.String(512), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_kyc_documents_user_id", "kyc_documents", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_kyc_documents_user_id", table_name="kyc_documents")
    op.drop_table("kyc_documents")
    op.execute("DROP TYPE IF EXISTS kyc_doc_type_enum")
    op.drop_column("users", "kyc_rejection_reason")
    op.drop_column("users", "kyc_reviewed_at")
    op.drop_column("users", "kyc_submitted_at")
