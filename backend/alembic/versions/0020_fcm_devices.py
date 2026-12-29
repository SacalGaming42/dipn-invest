"""create fcm_devices table — issue #285

Revision ID: 0020
Revises: 0019
Create Date: 2026-05-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: Union[str, None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fcm_devices",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(512), nullable=False),
        sa.Column("platform", sa.Enum("web", "ios", "android", name="fcm_platform"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "token", name="uq_fcm_device_user_token"),
    )
    op.create_index("ix_fcm_devices_user_id", "fcm_devices", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_fcm_devices_user_id", "fcm_devices")
    op.drop_table("fcm_devices")
    op.execute("DROP TYPE IF EXISTS fcm_platform")
