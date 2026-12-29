"""Price alert endpoints + background trigger task — issue #14 / #263.

Premium-only: free tier gets 403 on create.
Background task polls bvb_feed every 30s and fires triggered alerts.

Alert types:
  price        — triggers when last_price crosses threshold (direction: above|below)
  pct_move     — triggers when |change_pct| >= threshold % on the day
                  direction: "up" (only positive move), "down" (only negative), "either"
  volume_spike — triggers when volume >= threshold (absolute; direction always "above")
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis
from app.core.database import get_db
from app.models.price_alert import PriceAlert
from app.services import bvb_feed
from app.services.notifications import NotificationType, publish_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/alerts", tags=["alerts"])


_ALERT_TYPE_PATTERN = "^(price|pct_move|volume_spike)$"
_DIRECTION_PATTERN = "^(above|below|up|down|either)$"


class AlertCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)
    alert_type: str = Field(default="price", pattern=_ALERT_TYPE_PATTERN)
    threshold: float = Field(gt=0)
    direction: str = Field(pattern=_DIRECTION_PATTERN)

    # NB: must be a @model_validator — FastAPI validates request bodies via the
    # pydantic-core schema and never calls an overridden model_validate(), so
    # the previous classmethod override was dead code and incompatible
    # type/direction combos (which then never trigger) were accepted.
    @model_validator(mode="after")
    def _direction_matches_type(self) -> "AlertCreate":
        if self.alert_type == "price" and self.direction not in ("above", "below"):
            raise ValueError("price alerts require direction 'above' or 'below'")
        if self.alert_type == "pct_move" and self.direction not in ("up", "down", "either"):
            raise ValueError("pct_move alerts require direction 'up', 'down', or 'either'")
        if self.alert_type == "volume_spike" and self.direction != "above":
            raise ValueError("volume_spike alerts require direction 'above'")
        return self


class AlertUpdate(BaseModel):
    threshold: float | None = Field(default=None, gt=0)
    direction: str | None = Field(default=None, pattern=_DIRECTION_PATTERN)
    is_active: bool | None = None


class AlertResponse(BaseModel):
    id: int
    ticker: str
    alert_type: str
    threshold: float
    direction: str
    is_active: bool
    triggered_at: datetime | None
    model_config = {"from_attributes": True}


@router.get("", response_model=list[AlertResponse])
async def list_alerts(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AlertResponse]:
    result = await db.execute(
        select(PriceAlert)
        .where(PriceAlert.user_id == current_user.id)
        .order_by(PriceAlert.id.desc())
    )
    return result.scalars().all()


@router.post("", response_model=AlertResponse, status_code=201)
async def create_alert(
    body: AlertCreate,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertResponse:
    if current_user.subscription_tier != "premium":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "premium_required",
                "code": "PREM_REQUIRED",
                "message": "Price alerts are available on the Premium plan.",
            },
        )

    alert = PriceAlert(
        user_id=current_user.id,
        ticker=body.ticker.upper(),
        alert_type=body.alert_type,
        threshold=body.threshold,
        direction=body.direction,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert


@router.patch("/{alert_id}", response_model=AlertResponse)
async def update_alert(
    alert_id: int,
    body: AlertUpdate,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertResponse:
    if current_user.subscription_tier != "premium":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "premium_required",
                "code": "PREM_REQUIRED",
                "message": "Price alerts are available on the Premium plan.",
            },
        )

    result = await db.execute(
        select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == current_user.id)
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail={"error": "alert_not_found", "code": "ALERT_404"})

    if body.threshold is not None:
        alert.threshold = body.threshold
    if body.direction is not None:
        alert.direction = body.direction
    if body.is_active is True and not alert.is_active:
        alert.is_active = True
        alert.triggered_at = None
    elif body.is_active is False:
        alert.is_active = False

    await db.commit()
    await db.refresh(alert)
    return alert


@router.delete("/{alert_id}", status_code=204)
async def delete_alert(
    alert_id: int,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == current_user.id)
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail={"error": "alert_not_found", "code": "ALERT_404"})
    await db.delete(alert)
    await db.commit()


# ---------------------------------------------------------------------------
# Background polling task — started by lifespan in main.py
# ---------------------------------------------------------------------------

async def _check_alerts_once(db_factory, redis: aioredis.Redis) -> None:
    """Check all active alerts against current BVB prices and trigger matches."""
    async with db_factory() as db:
        result = await db.execute(select(PriceAlert).where(PriceAlert.is_active == True))
        alerts = result.scalars().all()

    for alert in alerts:
        try:
            quote = await bvb_feed.get_quote(alert.ticker, "premium", redis)
        except Exception:
            continue

        price = quote["last_price"]
        change_pct = quote.get("change_pct", 0.0)
        volume = quote.get("volume", 0)

        atype = alert.alert_type or "price"
        if atype == "price":
            triggered = (
                (alert.direction == "above" and price >= alert.threshold) or
                (alert.direction == "below" and price <= alert.threshold)
            )
            notif_body = f"{alert.ticker} a atins {price:.2f} RON (prag: {alert.threshold:.2f} RON)"
            notif_title = f"Alertă preț: {alert.ticker}"
        elif atype == "pct_move":
            if alert.direction == "up":
                triggered = change_pct >= alert.threshold
            elif alert.direction == "down":
                triggered = change_pct <= -alert.threshold
            else:  # either
                triggered = abs(change_pct) >= alert.threshold
            notif_body = f"{alert.ticker} a variat {change_pct:+.2f}% astăzi (prag: ±{alert.threshold:.1f}%)"
            notif_title = f"Alertă variație: {alert.ticker}"
        elif atype == "volume_spike":
            triggered = volume >= alert.threshold
            notif_body = f"{alert.ticker} volum: {volume:,} (prag: {int(alert.threshold):,})"
            notif_title = f"Alertă volum: {alert.ticker}"
        else:
            triggered = False
            notif_body = ""
            notif_title = ""

        if not triggered:
            continue

        async with db_factory() as db:
            result = await db.execute(select(PriceAlert).where(PriceAlert.id == alert.id))
            fresh = result.scalar_one_or_none()
            if not fresh or not fresh.is_active:
                continue
            fresh.is_active = False
            fresh.triggered_at = datetime.now(timezone.utc)
            await db.commit()

            try:
                await publish_notification(
                    redis,
                    user_id=alert.user_id,
                    notification_type=NotificationType.PRICE_ALERT,
                    title=notif_title,
                    body=notif_body,
                )
            except Exception as exc:
                # Pub/sub is fire-and-forget — if the publish itself failed the
                # user would never hear about the trigger. Re-arm the alert so
                # the next poll cycle retries instead of losing it forever.
                fresh.is_active = True
                fresh.triggered_at = None
                await db.commit()
                logger.warning("Alert %s publish failed, re-armed: %s", alert.id, exc)
                continue

        logger.info("Alert %s (%s) triggered for user %s", alert.id, atype, alert.user_id)


async def run_alert_poller(db_factory, redis: aioredis.Redis) -> None:
    """Infinite loop — poll BVB prices every 30 seconds."""
    while True:
        try:
            await _check_alerts_once(db_factory, redis)
        except Exception as exc:
            logger.error("Alert poller error: %s", exc)
        await asyncio.sleep(30)
