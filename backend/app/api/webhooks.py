"""Stripe webhook handler — issue #205.

POST /api/v1/webhooks/stripe

Handles:
  checkout.session.completed     → flip user to premium, store stripe IDs
  invoice.payment_succeeded      → reset failure count, record local Invoice
  invoice.payment_failed         → dunning: increment failures, email, downgrade at 3
  customer.subscription.deleted  → downgrade user to free
"""
import logging
from datetime import datetime, timezone

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.subscription import Invoice, Subscription
from app.models.users import User
from app.services import stripe_service
from app.services.email import send_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

_DUNNING_MAX = stripe_service.DUNNING_MAX_FAILURES


async def _get_sub_by_stripe_id(stripe_sub_id: str, db: AsyncSession) -> Subscription | None:
    result = await db.execute(
        select(Subscription).where(Subscription.stripe_subscription_id == stripe_sub_id)
    )
    return result.scalar_one_or_none()


async def _get_user(user_id: int, db: AsyncSession) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def _handle_checkout_completed(session: dict, db: AsyncSession) -> None:
    user_id = int(session.get("client_reference_id") or 0)
    if not user_id:
        return

    user = await _get_user(user_id, db)
    if not user:
        return

    stripe_sub_id: str = session.get("subscription", "")
    stripe_customer_id: str = session.get("customer", "")

    result = await db.execute(select(Subscription).where(Subscription.user_id == user_id))
    sub = result.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if sub:
        sub.tier = "premium"
        sub.status = "active"
        sub.stripe_customer_id = stripe_customer_id
        sub.stripe_subscription_id = stripe_sub_id
        sub.payment_failure_count = 0
    else:
        sub = Subscription(
            user_id=user_id,
            tier="premium",
            billing_cycle="monthly",
            status="active",
            stripe_customer_id=stripe_customer_id,
            stripe_subscription_id=stripe_sub_id,
            payment_failure_count=0,
        )
        db.add(sub)

    user.subscription_tier = "premium"
    await db.commit()
    logger.info("checkout.session.completed: user %d upgraded to premium", user_id)


async def _handle_payment_succeeded(invoice_obj: dict, db: AsyncSession) -> None:
    stripe_sub_id: str = invoice_obj.get("subscription", "")
    if not stripe_sub_id:
        return

    sub = await _get_sub_by_stripe_id(stripe_sub_id, db)
    if not sub:
        return

    sub.payment_failure_count = 0
    sub.status = "active"

    amount_paid = (invoice_obj.get("amount_paid") or 0) / 100.0
    if amount_paid > 0:
        db.add(Invoice(
            user_id=sub.user_id,
            subscription_id=sub.id,
            amount=amount_paid,
            issued_at=datetime.now(timezone.utc),
        ))

    await db.commit()


async def _handle_payment_failed(invoice_obj: dict, db: AsyncSession) -> None:
    stripe_sub_id: str = invoice_obj.get("subscription", "")
    if not stripe_sub_id:
        return

    sub = await _get_sub_by_stripe_id(stripe_sub_id, db)
    if not sub:
        return

    sub.payment_failure_count += 1
    attempt = sub.payment_failure_count

    user = await _get_user(sub.user_id, db)
    if user:
        try:
            await send_email(
                to=user.email,
                subject="Plată eșuată — abonament DIPN Invest Premium",
                body=(
                    f"Bună ziua,\n\n"
                    f"Nu am putut procesa plata pentru abonamentul tău Premium "
                    f"(încercarea {attempt}/{_DUNNING_MAX}).\n\n"
                    f"Te rugăm să actualizezi metoda de plată în cont.\n\n"
                    f"Dacă plata eșuează de {_DUNNING_MAX} ori consecutiv, "
                    f"abonamentul va fi retrogradat la planul Free.\n\n"
                    f"Echipa DIPN Invest"
                ),
            )
        except Exception as exc:
            logger.warning("Failed to send dunning email for user %d: %s", sub.user_id, exc)

    if attempt >= _DUNNING_MAX:
        sub.tier = "free"
        sub.status = "past_due"
        sub.payment_failure_count = 0
        if user:
            user.subscription_tier = "free"
        logger.info("Downgraded user %d to free after %d payment failures", sub.user_id, _DUNNING_MAX)

    await db.commit()


async def _handle_subscription_deleted(stripe_sub: dict, db: AsyncSession) -> None:
    stripe_sub_id: str = stripe_sub.get("id", "")
    sub = await _get_sub_by_stripe_id(stripe_sub_id, db)
    if not sub:
        return

    sub.tier = "free"
    sub.status = "cancelled"
    sub.stripe_subscription_id = None

    user = await _get_user(sub.user_id, db)
    if user:
        user.subscription_tier = "free"

    await db.commit()
    logger.info("customer.subscription.deleted: user %d downgraded to free", sub.user_id)


@router.post("/stripe", status_code=200)
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.warning("Stripe webhook received but STRIPE_WEBHOOK_SECRET not configured — ignoring")
        return {"received": True}

    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        event = stripe_service.construct_webhook_event(payload, sig_header)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=400, detail={"error": "invalid_signature"})

    event_type: str = event["type"]
    data = event["data"]["object"]

    match event_type:
        case "checkout.session.completed":
            await _handle_checkout_completed(data, db)
        case "invoice.payment_succeeded":
            await _handle_payment_succeeded(data, db)
        case "invoice.payment_failed":
            await _handle_payment_failed(data, db)
        case "customer.subscription.deleted":
            await _handle_subscription_deleted(data, db)
        case _:
            logger.debug("Unhandled Stripe event: %s", event_type)

    return {"received": True}
