"""Stripe billing helpers — issue #205.

Thin async wrappers over the stripe SDK so callers stay fully async.
All stripe SDK calls are blocking; we run them in a thread via asyncio.to_thread.
"""
import asyncio
import logging
from datetime import datetime, timezone, timedelta

import stripe

from app.core.config import settings

logger = logging.getLogger(__name__)

DUNNING_MAX_FAILURES = 3


def _get_client() -> stripe.StripeClient:
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


async def get_or_create_customer(email: str, user_id: int, existing_customer_id: str | None) -> str:
    """Return existing Stripe customer ID or create a new one."""
    if existing_customer_id:
        return existing_customer_id

    def _create():
        client = _get_client()
        return client.customers.create(params={
            "email": email,
            "metadata": {"user_id": str(user_id)},
        })

    customer = await asyncio.to_thread(_create)
    return customer.id


async def create_checkout_session(
    customer_id: str,
    price_id: str,
    user_id: int,
    success_url: str,
    cancel_url: str,
) -> str:
    """Create a Stripe Checkout Session and return the session URL."""
    def _create():
        client = _get_client()
        return client.checkout.sessions.create(params={
            "customer": customer_id,
            "line_items": [{"price": price_id, "quantity": 1}],
            "mode": "subscription",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(user_id),
        })

    session = await asyncio.to_thread(_create)
    return session.url


async def retrieve_subscription(stripe_subscription_id: str) -> dict:
    """Fetch a Stripe Subscription object (for reconcile)."""
    def _get():
        client = _get_client()
        return client.subscriptions.retrieve(stripe_subscription_id)

    sub = await asyncio.to_thread(_get)
    return {
        "id": sub.id,
        "status": sub.status,
        "current_period_end": sub.current_period_end,
        "cancel_at_period_end": sub.cancel_at_period_end,
    }


async def cancel_at_period_end(stripe_subscription_id: str) -> None:
    """Flag a Stripe subscription to cancel at the end of the current period."""
    def _update():
        client = _get_client()
        client.subscriptions.update(
            stripe_subscription_id,
            params={"cancel_at_period_end": True},
        )

    await asyncio.to_thread(_update)


def construct_webhook_event(payload: bytes, sig_header: str) -> stripe.Event:
    """Verify Stripe webhook signature and return the event. Raises on failure."""
    return stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)


def next_billing_from_period_end(period_end: int) -> datetime:
    return datetime.fromtimestamp(period_end, tz=timezone.utc)
