"""Subscription cancellations table — issue #265.

Revision ID: 0030
Rebased after #309 took 0029 for the alerts.direction widen.
"""
from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

REASON_ENUM = sa.Enum(
    "price", "usability", "no-time", "missing-feature", "other",
    name="cancel_reason_enum",
)


def upgrade() -> None:
    op.create_table(
        "subscription_cancellations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("reason", REASON_ENUM, nullable=False),
        sa.Column("comment", sa.Text, nullable=True),
        sa.Column("cancelled_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column("effective_at", sa.DateTime, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("subscription_cancellations")
    REASON_ENUM.drop(op.get_bind(), checkfirst=True)
