"""Daily Stripe reconcile job — issue #205.

Compares each active premium subscription in the local DB against Stripe.
If Stripe says the subscription is past_due, cancelled, or unpaid, we
downgrade the user locally so we never serve premium features for free.

Runs every 24h in the FastAPI lifespan background task pool.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.subscription import Subscription
from app.models.subscription_cancellation import SubscriptionCancellation
from app.models.users import User
from app.services import stripe_service

logger = logging.getLogger(__name__)

_RECONCILE_INTERVAL_HOURS = 24
_STARTUP_DELAY_SECONDS = 60
_STRIPE_ACTIVE_STATUSES = {"active", "trialing"}


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def _process_pending_cancellations() -> int:
    """Flip 'cancelling' subscriptions to free once their effective date passes.

    POST /subscriptions/cancel only records the intent (status='cancelling' +
    a SubscriptionCancellation row with effective_at); without this job the
    user kept premium forever. Runs regardless of Stripe configuration —
    stub-billing subscriptions need it too.
    """
    now = datetime.now(timezone.utc)
    flipped = 0
    async with AsyncSessionLocal() as db:
        subs = (await db.execute(
            select(Subscription).where(Subscription.status == "cancelling")
        )).scalars().all()

        for sub in subs:
            row = (await db.execute(
                select(SubscriptionCancellation)
                .where(SubscriptionCancellation.user_id == sub.user_id)
                .order_by(SubscriptionCancellation.cancelled_at.desc())
                .limit(1)
            )).scalars().first()
            effective_at = (row.effective_at if row else None) or sub.next_billing_date
            if effective_at is None or _as_utc(effective_at) > now:
                continue

            sub.tier = "free"
            sub.status = "cancelled"
            sub.next_billing_date = None
            user = (await db.execute(
                select(User).where(User.id == sub.user_id)
            )).scalar_one_or_none()
            if user:
                user.subscription_tier = "free"
            logger.info("Cancellation effective: user %d downgraded to free", sub.user_id)
            flipped += 1

        if flipped:
            await db.commit()
    return flipped


async def _reconcile() -> int:
    if not settings.STRIPE_SECRET_KEY:
        logger.debug("Stripe reconcile skipped — STRIPE_SECRET_KEY not configured")
        return 0

    fixed = 0
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Subscription).where(
                Subscription.tier == "premium",
                Subscription.stripe_subscription_id.isnot(None),
            )
        )
        subs = result.scalars().all()

        for sub in subs:
            try:
                stripe_sub = await stripe_service.retrieve_subscription(sub.stripe_subscription_id)
            except Exception as exc:
                logger.warning("Reconcile: failed to fetch Stripe sub %s: %s", sub.stripe_subscription_id, exc)
                continue

            if stripe_sub["status"] not in _STRIPE_ACTIVE_STATUSES:
                logger.info(
                    "Reconcile: sub %s status=%s — downgrading user %d",
                    sub.stripe_subscription_id, stripe_sub["status"], sub.user_id,
                )
                sub.tier = "free"
                sub.status = stripe_sub["status"]

                user_result = await db.execute(select(User).where(User.id == sub.user_id))
                user = user_result.scalar_one_or_none()
                if user:
                    user.subscription_tier = "free"
                fixed += 1
            else:
                # Keep next_billing_date in sync with Stripe period end.
                period_end = stripe_sub.get("current_period_end")
                if period_end:
                    sub.next_billing_date = stripe_service.next_billing_from_period_end(period_end)

        if fixed:
            await db.commit()

    logger.info("Stripe reconcile complete: %d subscription(s) corrected", fixed)
    return fixed


async def run_stripe_reconcile_loop() -> None:
    # Short startup delay instead of a full interval-first sleep: frequent
    # redeploys would otherwise mean pending cancellations never get processed.
    await asyncio.sleep(_STARTUP_DELAY_SECONDS)
    while True:
        try:
            await _process_pending_cancellations()
        except Exception:
            logger.exception("Pending-cancellation processing error")
        try:
            await _reconcile()
        except Exception:
            logger.exception("Stripe reconcile loop error")
        await asyncio.sleep(_RECONCILE_INTERVAL_HOURS * 3600)
