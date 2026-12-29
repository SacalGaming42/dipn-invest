"""Subscription endpoints — issues #32 #75 #205.

POST /api/v1/subscriptions/checkout  create Stripe Checkout Session (real) or stub upgrade (demo)
POST /api/v1/subscriptions/upgrade   stub upgrade — kept for demo/test mode when Stripe not configured
GET  /api/v1/subscriptions/me        current subscription status + commission rates
GET  /api/v1/subscriptions/plans     public pricing + commission info (QA #4)
GET  /api/v1/invoices                paginated invoice list
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis

from app.api.deps import get_current_user, get_redis
from app.core.config import settings
from app.core.database import get_db
from app.models.subscription import Invoice, Subscription
from app.schemas.common import PaginatedResponse
from app.services.notifications import NotificationType, publish_notification
from app.services import stripe_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["subscriptions"])

PREMIUM_MONTHLY_PRICE = 34.99
PREMIUM_YEARLY_PRICE = 349.99

FREE_COMMISSION_PCT = 0.005    # 0.5%
FREE_COMMISSION_MIN = 5.0      # 5 RON minimum
# Premium tier = zero commission. The 0.2% / 1 RON model was replaced
# with a flat-fee subscription: users pay the monthly/yearly price and
# every trade is free. Both values stay in the schema so the existing
# response shape doesn't break.
PREMIUM_COMMISSION_PCT = 0.0
PREMIUM_COMMISSION_MIN = 0.0


class UpgradeRequest(BaseModel):
    billing_cycle: str = Field(default="monthly", pattern="^(monthly|yearly)$")


class SubscriptionResponse(BaseModel):
    id: int
    tier: str
    billing_cycle: str
    next_billing_date: datetime | None
    status: str
    commission_pct: float
    commission_min: float
    model_config = {"from_attributes": True}

    @classmethod
    def from_sub(cls, sub: "Subscription") -> "SubscriptionResponse":
        pct = PREMIUM_COMMISSION_PCT if sub.tier == "premium" else FREE_COMMISSION_PCT
        min_fee = PREMIUM_COMMISSION_MIN if sub.tier == "premium" else FREE_COMMISSION_MIN
        return cls(
            id=sub.id,
            tier=sub.tier,
            billing_cycle=sub.billing_cycle,
            next_billing_date=sub.next_billing_date,
            status=sub.status,
            commission_pct=pct,
            commission_min=min_fee,
        )


class PlanInfo(BaseModel):
    tier: str
    monthly_price: float | None
    yearly_price: float | None
    commission_pct: float
    commission_min: float
    features: list[str]


@router.get("/subscriptions/plans", response_model=list[PlanInfo])
async def list_plans() -> list[PlanInfo]:
    return [
        PlanInfo(
            tier="free",
            monthly_price=None,
            yearly_price=None,
            commission_pct=FREE_COMMISSION_PCT,
            commission_min=FREE_COMMISSION_MIN,
            features=[
                "Date BVB cu întârziere 15 min",
                "1 listă de urmărire",
                "Istoric ordine 30 zile",
                "Module educație de bază",
                "Paper trading",
            ],
        ),
        PlanInfo(
            tier="premium",
            monthly_price=PREMIUM_MONTHLY_PRICE,
            yearly_price=PREMIUM_YEARLY_PRICE,
            commission_pct=PREMIUM_COMMISSION_PCT,
            commission_min=PREMIUM_COMMISSION_MIN,
            features=[
                "Tranzacții nelimitate fără comision",
                "Liste de urmărire nelimitate",
                "Istoric ordine complet + export",
                "Alerte de preț",
                "Grafice avansate",
                "Toate modulele educație",
            ],
        ),
    ]


@router.get("/subscriptions/me", response_model=SubscriptionResponse)
async def get_my_subscription(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    result = await db.execute(
        select(Subscription).where(Subscription.user_id == current_user.id)
    )
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail={"error": "subscription_not_found", "code": "SUB_404"})
    return SubscriptionResponse.from_sub(sub)


@router.post("/subscriptions/upgrade", response_model=SubscriptionResponse, status_code=201)
async def upgrade_subscription(
    body: UpgradeRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> SubscriptionResponse:
    result = await db.execute(
        select(Subscription).where(Subscription.user_id == current_user.id)
    )
    sub = result.scalar_one_or_none()

    if sub and sub.tier == "premium":
        raise HTTPException(status_code=400, detail={"error": "already_premium", "code": "ALREADY_PREM"})

    now = datetime.now(timezone.utc)
    next_billing = now + (timedelta(days=365) if body.billing_cycle == "yearly" else timedelta(days=30))
    amount = PREMIUM_YEARLY_PRICE if body.billing_cycle == "yearly" else PREMIUM_MONTHLY_PRICE

    if sub:
        sub.tier = "premium"
        sub.billing_cycle = body.billing_cycle
        sub.next_billing_date = next_billing
        sub.status = "active"
    else:
        sub = Subscription(
            user_id=current_user.id,
            tier="premium",
            billing_cycle=body.billing_cycle,
            next_billing_date=next_billing,
            status="active",
        )
        db.add(sub)
        await db.flush()

    invoice = Invoice(
        user_id=current_user.id,
        subscription_id=sub.id,
        amount=amount,
        issued_at=now,
    )
    db.add(invoice)

    current_user.subscription_tier = "premium"

    await db.commit()
    await db.refresh(sub)

    try:
        await publish_notification(
            redis,
            user_id=current_user.id,
            notification_type=NotificationType.SUBSCRIPTION,
            title="Abonament Premium activat",
            body=(
                f"Abonamentul tău Premium ({body.billing_cycle}) este acum activ. "
                f"Următoarea facturare: {next_billing.strftime('%d.%m.%Y')}."
            ),
        )
    except Exception as exc:
        logger.warning("Failed to publish upgrade notification for user %s: %s", current_user.id, exc)

    return SubscriptionResponse.from_sub(sub)


class ChangeCycleRequest(BaseModel):
    billing_cycle: str = Field(pattern="^(monthly|yearly)$")


@router.post("/subscriptions/change-billing-cycle", response_model=SubscriptionResponse)
async def change_billing_cycle(
    body: ChangeCycleRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> SubscriptionResponse:
    """Toggle a Premium subscription between monthly and yearly.

    MVP semantics: no proration. Resets next_billing_date based on the new
    cycle starting from now. Creates an invoice for the new amount so the
    user has an audit trail. Real Stripe-driven proration ships when
    STRIPE_SECRET_KEY is wired (see #205).
    """
    result = await db.execute(select(Subscription).where(Subscription.user_id == current_user.id))
    sub = result.scalar_one_or_none()
    if not sub or sub.tier != "premium":
        raise HTTPException(
            status_code=400,
            detail={"error": "not_premium", "code": "NOT_PREM", "message": "Doar abonamentele Premium pot schimba ciclul de facturare."},
        )
    if sub.billing_cycle == body.billing_cycle:
        raise HTTPException(
            status_code=400,
            detail={"error": "same_cycle", "code": "SAME_CYCLE", "message": "Deja ești pe ciclul ales."},
        )

    now = datetime.now(timezone.utc)
    sub.billing_cycle = body.billing_cycle
    sub.next_billing_date = now + (timedelta(days=365) if body.billing_cycle == "yearly" else timedelta(days=30))
    amount = PREMIUM_YEARLY_PRICE if body.billing_cycle == "yearly" else PREMIUM_MONTHLY_PRICE

    invoice = Invoice(
        user_id=current_user.id,
        subscription_id=sub.id,
        amount=amount,
        issued_at=now,
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(sub)

    try:
        await publish_notification(
            redis,
            user_id=current_user.id,
            notification_type=NotificationType.SUBSCRIPTION,
            title="Ciclu de facturare schimbat",
            body=(
                f"Abonamentul tău Premium este acum {body.billing_cycle}. "
                f"Următoarea facturare: {sub.next_billing_date.strftime('%d.%m.%Y')}."
            ),
        )
    except Exception as exc:
        logger.warning("Failed to publish change-cycle notification for user %s: %s", current_user.id, exc)

    return SubscriptionResponse.from_sub(sub)


@router.post("/subscriptions/downgrade", response_model=SubscriptionResponse)
async def downgrade_subscription(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> SubscriptionResponse:
    """Cancel Premium and revert to Free immediately.

    MVP semantics: immediate downgrade with no proration / no refund — the
    user paid in our stubbed billing, but Premium access stops now. When
    real Stripe billing ships we should switch to cancel-at-period-end
    (keep premium until next_billing_date, then flip).
    """
    result = await db.execute(select(Subscription).where(Subscription.user_id == current_user.id))
    sub = result.scalar_one_or_none()
    if not sub or sub.tier != "premium":
        raise HTTPException(
            status_code=400,
            detail={"error": "not_premium", "code": "NOT_PREM", "message": "Nu există un abonament Premium activ de retrogradat."},
        )

    sub.tier = "free"
    sub.status = "cancelled"
    sub.next_billing_date = None
    current_user.subscription_tier = "free"

    await db.commit()
    await db.refresh(sub)

    try:
        await publish_notification(
            redis,
            user_id=current_user.id,
            notification_type=NotificationType.SUBSCRIPTION,
            title="Premium anulat",
            body="Ai revenit pe planul Free. Poți reactiva Premium oricând din Setări → Abonament.",
        )
    except Exception as exc:
        logger.warning("Failed to publish downgrade notification for user %s: %s", current_user.id, exc)

    return SubscriptionResponse.from_sub(sub)


class CheckoutResponse(BaseModel):
    url: str


@router.post("/subscriptions/checkout", response_model=CheckoutResponse)
async def create_checkout_session(
    body: UpgradeRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> CheckoutResponse:
    """Return a Stripe Checkout URL. Falls back to stub upgrade when Stripe is not configured."""
    result = await db.execute(select(Subscription).where(Subscription.user_id == current_user.id))
    sub = result.scalar_one_or_none()

    if sub and sub.tier == "premium":
        raise HTTPException(status_code=400, detail={"error": "already_premium", "code": "ALREADY_PREM"})

    if not settings.STRIPE_SECRET_KEY:
        # Demo / test mode: perform upgrade immediately and return local success URL.
        await upgrade_subscription(body, current_user, db, redis)
        url = f"{settings.FRONTEND_URL}/settings?tab=subscription&upgraded=1"
        return CheckoutResponse(url=url)

    price_id = (
        settings.STRIPE_PRICE_ID_YEARLY
        if body.billing_cycle == "yearly"
        else settings.STRIPE_PRICE_ID_MONTHLY
    )
    if not price_id:
        raise HTTPException(
            status_code=503,
            detail={"error": "stripe_not_configured", "code": "STRIPE_503"},
        )

    customer_id = await stripe_service.get_or_create_customer(
        email=current_user.email,
        user_id=current_user.id,
        existing_customer_id=sub.stripe_customer_id if sub else None,
    )

    # Persist customer ID so we can reuse it on future checkouts.
    if sub and not sub.stripe_customer_id:
        sub.stripe_customer_id = customer_id
        await db.commit()

    success_url = (
        f"{settings.FRONTEND_URL}/settings?tab=subscription&upgraded=1"
        "&session_id={CHECKOUT_SESSION_ID}"
    )
    cancel_url = f"{settings.FRONTEND_URL}/settings?tab=subscription"

    url = await stripe_service.create_checkout_session(
        customer_id=customer_id,
        price_id=price_id,
        user_id=current_user.id,
        success_url=success_url,
        cancel_url=cancel_url,
    )
    return CheckoutResponse(url=url)


@router.get("/invoices", response_model=PaginatedResponse)
async def list_invoices(
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse:
    total = (await db.execute(
        select(func.count()).where(Invoice.user_id == current_user.id)
    )).scalar_one()

    result = await db.execute(
        select(Invoice)
        .where(Invoice.user_id == current_user.id)
        .order_by(Invoice.issued_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = [
        {
            "id": inv.id,
            "amount": inv.amount,
            "issued_at": inv.issued_at.isoformat(),
            "pdf_path": inv.pdf_path,
        }
        for inv in result.scalars().all()
    ]
    return PaginatedResponse(items=items, total=total, page=page, per_page=per_page)


# ---------------------------------------------------------------------------
# Cancel / Downgrade — issue #265
# ---------------------------------------------------------------------------

class CancelRequest(BaseModel):
    reason: str = Field(pattern="^(price|usability|no-time|missing-feature|other)$")
    comment: str | None = Field(default=None, max_length=1000)


class CancelResponse(BaseModel):
    effective_at: datetime
    message: str


@router.post("/subscriptions/cancel", response_model=CancelResponse)
async def cancel_subscription(
    body: CancelRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CancelResponse:
    from app.models.subscription_cancellation import SubscriptionCancellation

    result = await db.execute(
        select(Subscription).where(Subscription.user_id == current_user.id)
    )
    sub = result.scalar_one_or_none()
    if not sub or sub.tier == "free":
        raise HTTPException(
            status_code=400,
            detail={"error": "not_premium", "code": "NOT_PREMIUM"},
        )

    now = datetime.now(timezone.utc)
    effective_at = sub.next_billing_date or (now + timedelta(days=30))

    # Stop Stripe billing first — if this fails, surface the error instead of
    # recording a local cancel that Stripe would keep charging for.
    if sub.stripe_subscription_id and settings.STRIPE_SECRET_KEY:
        try:
            await stripe_service.cancel_at_period_end(sub.stripe_subscription_id)
        except Exception as exc:
            logger.error("Stripe cancel_at_period_end failed for sub %s: %s",
                         sub.stripe_subscription_id, exc)
            raise HTTPException(
                status_code=502,
                detail={"error": "stripe_cancel_failed", "code": "STRIPE_CANCEL_FAILED"},
            ) from exc

    # Schedule cancel — keeps premium until effective_at; the daily
    # subscription-maintenance loop (stripe_reconcile.py) flips the tier when
    # the date passes.
    sub.status = "cancelling"

    cancellation = SubscriptionCancellation(
        user_id=current_user.id,
        reason=body.reason,
        comment=body.comment,
        cancelled_at=now,
        effective_at=effective_at,
    )
    db.add(cancellation)
    await db.commit()

    logger.info("User %s cancelled subscription, effective %s", current_user.id, effective_at)
    return CancelResponse(
        effective_at=effective_at,
        message=f"Abonamentul tău va rămâne activ până la {effective_at.strftime('%d %B %Y')}.",
    )


# NB: the original POST /subscriptions/downgrade lives above (#326). This PR
# only adds POST /subscriptions/cancel + the subscription_cancellations table.
