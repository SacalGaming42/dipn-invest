"""Background poller that triggers pending paper stop-limit orders (#330).

`POST /orders` leaves paper stop_limit orders in status="pending"; this loop
checks them against current quotes every 30 seconds and fills them via the
same `_fill_paper_order` path used for instant paper fills.

MVP semantics — an order fills in the cycle where it is both triggered and
marketable at its limit price:
- buy:  fills when stop_price <= last_price <= limit price
- sell: fills when limit price <= last_price <= stop_price
If the price gaps past the limit, the order stays pending (a resting limit).
A sell whose holding no longer covers the quantity at trigger time is marked
"rejected" so it doesn't re-trigger forever.
"""

import asyncio
import logging

from fastapi import HTTPException
from sqlalchemy import select

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.orders import Order
from app.models.users import User

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 30


def _should_fill(order: Order, last_price: float) -> bool:
    stop = float(order.stop_price)
    limit = float(order.price) if order.price is not None else None
    if order.order_type == "buy":
        triggered = last_price >= stop
        marketable = limit is None or last_price <= limit
    else:
        triggered = last_price <= stop
        marketable = limit is None or last_price >= limit
    return triggered and marketable


async def _check_stop_limits_once(db_factory, redis: aioredis.Redis) -> None:
    # Local import: orders.py is a route module; importing at call time avoids
    # any import-order surprises with router autodiscovery.
    from app.api.orders import _fill_paper_order
    from app.services import bvb_feed

    async with db_factory() as db:
        pending_ids = (await db.execute(
            select(Order.id).where(
                Order.is_paper.is_(True),
                Order.execution_type == "stop_limit",
                Order.status == "pending",
            )
        )).scalars().all()

    for order_id in pending_ids:
        async with db_factory() as db:
            order = (await db.execute(
                select(Order).where(Order.id == order_id, Order.status == "pending")
            )).scalar_one_or_none()
            if order is None or order.stop_price is None:
                continue

            try:
                quote = await bvb_feed.get_quote(order.ticker, "premium", redis, db=db)
                last_price = float(quote["last_price"])
            except Exception:
                continue  # no quote this cycle — retry next time

            if not _should_fill(order, last_price):
                continue

            user = (await db.execute(
                select(User).where(User.id == order.user_id)
            )).scalar_one_or_none()
            if user is None:
                continue

            try:
                await _fill_paper_order(order, user, db, redis)
                await db.commit()
                logger.info(
                    "Stop-limit order %s filled for user %s (%s %s @ stop %s)",
                    order.id, user.id, order.order_type, order.ticker, order.stop_price,
                )
            except HTTPException as exc:
                await db.rollback()
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                if detail.get("error") == "insufficient_paper_quantity":
                    # Holding shrank since placement — terminal, stop re-checking.
                    order.status = "rejected"
                    await db.commit()
                    logger.info("Stop-limit order %s rejected: insufficient quantity", order.id)
                else:
                    logger.warning("Stop-limit order %s fill failed: %s", order.id, exc.detail)


async def run_stop_limit_poller() -> None:
    """Infinite loop — check pending paper stop-limit orders every 30 seconds."""
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        while True:
            try:
                await _check_stop_limits_once(AsyncSessionLocal, redis)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("Stop-limit poller error: %s", exc)
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
    finally:
        await redis.aclose()
