"""backfill subscriptions for users created before #145 — closes #150

Revision ID: 0013
Revises: 0012
Create Date: 2026-05-13

PR #145 introduced auto-creation of a free Subscription row at /auth/register.
Users registered BEFORE that PR have no row in `subscriptions` and get
404 SUB_404 on GET /subscriptions/me until they upgrade to Premium.

This migration backfills a Subscription(tier='free', billing_cycle='monthly',
status='active') for every user without one.

Idempotent — re-running is safe (the NOT IN clause skips already-backfilled
users).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO subscriptions (user_id, tier, billing_cycle, status)
        SELECT id, 'free', 'monthly', 'active'
        FROM users
        WHERE id NOT IN (SELECT user_id FROM subscriptions)
        """
    )


def downgrade() -> None:
    # One-shot data backfill; no inverse. To undo manually:
    #   DELETE FROM subscriptions WHERE tier='free' AND next_billing_date IS NULL;
    # (only safe if no free user has actually engaged with the row)
    pass
