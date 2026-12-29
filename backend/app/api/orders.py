import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.logging import log_event
from app.models.goldring_audit_log import GoldringAuditLog
from app.models.orders import Order
from app.models.portfolio_holdings import PortfolioHolding
from app.models.users import User
from app.schemas.orders import ModifyOrderRequest, OrderResponse, PlaceOrderRequest
from app.services import bvb_feed, goldring_client
from app.services.audit_logger import record_audit
from app.core.limiter import _get_real_ip
from app.services.goldring_client import GoldringError, GoldringUnavailableError
from app.services.notifications import NotificationType, publish_notification
from app.services.trade_confirmation import send_trade_confirmation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders", tags=["orders"])

_LIVE_KYC_REQUIRED = "kyc_required_for_live_trading"


async def _log_goldring(
    db: AsyncSession,
    *,
    user_id: int,
    action: str,
    order_id: int | None = None,
    goldring_order_id: str | None = None,
    request_payload: dict | None = None,
    response_payload: dict | None = None,
    status_code: int | None = None,
    error_msg: str | None = None,
) -> None:
    db.add(GoldringAuditLog(
        user_id=user_id,
        action=action,
        order_id=order_id,
        goldring_order_id=goldring_order_id,
        request_payload=json.dumps(request_payload) if request_payload else None,
        response_payload=json.dumps(response_payload) if response_payload else None,
        status_code=status_code,
        error_msg=error_msg,
    ))


def _assert_can_trade_live(user: User) -> None:
    if user.kyc_status != "approved":
        log_event(logger, "warning", "orders.live_blocked",
                  user_id=user.id, reason="kyc_not_approved",
                  kyc_status=user.kyc_status)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": _LIVE_KYC_REQUIRED, "code": 403},
        )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    body: PlaceOrderRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    log_event(logger, "info", "orders.place_started",
              user_id=current_user.id, ticker=body.ticker,
              order_type=body.order_type, execution_type=body.execution_type,
              quantity=body.quantity, price=body.price,
              stop_price=body.stop_price, validity=body.validity,
              is_paper=body.is_paper)

    if body.idempotency_key:
        existing = (await db.execute(
            select(Order).where(
                Order.user_id == current_user.id,
                Order.idempotency_key == body.idempotency_key,
            )
        )).scalar_one_or_none()
        if existing:
            log_event(logger, "info", "orders.idempotency_hit",
                      user_id=current_user.id, order_id=existing.id,
                      idempotency_key=body.idempotency_key)
            response.status_code = status.HTTP_200_OK
            return existing

    if not body.is_paper:
        _assert_can_trade_live(current_user)
        # GoldRing submission doesn't carry stop_price/execution_type yet — a
        # live stop_limit would silently execute as a plain limit order at the
        # limit price. Refuse until the broker payload supports stop orders.
        if body.execution_type == "stop_limit":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error": "stop_limit_not_supported_live", "code": 400},
            )

    order = Order(
        user_id=current_user.id,
        ticker=body.ticker,
        order_type=body.order_type,
        execution_type=body.execution_type,
        quantity=body.quantity,
        price=body.price,
        stop_price=body.stop_price,
        validity=body.validity,
        is_paper=body.is_paper,
        status="pending",
        idempotency_key=body.idempotency_key,
    )
    db.add(order)
    await db.flush()  # get order.id before GoldRing call
    flushed_order_id = order.id  # save before potential rollback expires the object

    if not body.is_paper:
        user_id_for_log = current_user.id  # save as plain int — safe after rollback
        api_key = _get_goldring_api_key(current_user)
        req_payload = {
            "ticker": body.ticker,
            "order_type": body.order_type,
            "quantity": body.quantity,
            "price": body.price,
            "validity": body.validity,
        }
        try:
            result = await goldring_client.place_order(
                api_key=api_key,
                ticker=body.ticker,
                order_type=body.order_type,
                quantity=body.quantity,
                price=body.price,
                validity=body.validity,
            )
            order.goldring_order_id = result.get("orderId") or result.get("id")
            order.status = "submitted"
            await _log_goldring(
                db, user_id=user_id_for_log, action="place_order",
                order_id=flushed_order_id, goldring_order_id=order.goldring_order_id,
                request_payload=req_payload, response_payload=result, status_code=200,
            )
            # MiFID audit row — durable compliance record
            await record_audit(db, "order_placed", user_id_for_log, _get_real_ip(request), {
                "order_id": flushed_order_id,
                "ticker": order.ticker,
                "order_type": order.order_type,
                "execution_type": order.execution_type,
                "quantity": str(order.quantity),
            })
            log_event(logger, "info", "orders.goldring_submitted",
                      user_id=user_id_for_log, order_id=flushed_order_id,
                      goldring_order_id=order.goldring_order_id,
                      ticker=order.ticker)
        except GoldringUnavailableError as exc:
            await db.rollback()
            await _log_goldring(
                db, user_id=user_id_for_log, action="place_order",
                order_id=None, request_payload=req_payload, error_msg=str(exc),
            )
            await db.commit()
            log_event(logger, "error", "orders.goldring_unavailable",
                      user_id=user_id_for_log, ticker=body.ticker, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"error": "goldring_unavailable", "code": "GOLDRING_UNAVAILABLE"},
            ) from exc
        except GoldringError as exc:
            await db.rollback()
            await _log_goldring(
                db, user_id=user_id_for_log, action="place_order",
                order_id=None, request_payload=req_payload,
                status_code=exc.status_code, error_msg=str(exc),
            )
            await db.commit()
            log_event(logger, "error", "orders.goldring_failed",
                      user_id=user_id_for_log, order_id=flushed_order_id,
                      ticker=body.ticker, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"error": "goldring_error", "message": str(exc), "code": 502},
            ) from exc
    else:
        # stop_limit paper orders stay pending until the stop price is crossed
        # (a background poller triggers them — see services/stop_limit_poller.py)
        if body.execution_type == "stop_limit":
            order.status = "pending"
        else:
            await _fill_paper_order(order, current_user, db, redis)

    order.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)

    log_event(logger, "info", "orders.place_done",
              user_id=current_user.id, order_id=order.id,
              ticker=order.ticker, status=order.status,
              is_paper=order.is_paper, execution_type=order.execution_type)

    return order


async def _fill_paper_order(
    order: Order,
    user: User,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> None:
    """Simulate an instant fill for a paper market/limit/FOK order."""
    if order.price is not None:
        fill_price = float(order.price)
        price_source = "limit"
    else:
        try:
            quote = await bvb_feed.get_quote(order.ticker, user.subscription_tier, redis, db=db)
            fill_price = float(quote["last_price"])
            price_source = "market_quote"
        except Exception as exc:
            log_event(logger, "warning", "orders.paper_fill_rejected",
                      user_id=user.id, order_id=order.id,
                      ticker=order.ticker, reason="quote_unavailable",
                      error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": "ticker_quote_unavailable", "ticker": order.ticker, "code": 404},
            ) from exc

    ticker = order.ticker.upper()
    result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.user_id == user.id,
            PortfolioHolding.ticker == ticker,
            PortfolioHolding.is_paper.is_(True),
        )
    )
    holding = result.scalar_one_or_none()

    if order.order_type == "buy":
        if holding:
            total_cost = holding.quantity * holding.avg_buy_price + order.quantity * fill_price
            holding.quantity += order.quantity
            holding.avg_buy_price = total_cost / holding.quantity
        else:
            db.add(PortfolioHolding(
                user_id=user.id,
                ticker=ticker,
                quantity=order.quantity,
                avg_buy_price=fill_price,
                is_paper=True,
            ))
    else:  # sell
        if not holding or holding.quantity < order.quantity:
            log_event(logger, "warning", "orders.paper_fill_rejected",
                      user_id=user.id, order_id=order.id, ticker=ticker,
                      reason="insufficient_quantity",
                      available=(float(holding.quantity) if holding else 0),
                      requested=order.quantity)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "insufficient_paper_quantity",
                    "available": float(holding.quantity) if holding else 0,
                    "requested": order.quantity,
                    "code": 400,
                },
            )
        holding.quantity -= order.quantity
        if holding.quantity == 0:
            await db.delete(holding)

    order.price = fill_price
    order.status = "filled"

    log_event(logger, "info", "orders.paper_filled",
              user_id=user.id, order_id=order.id, ticker=ticker,
              order_type=order.order_type, quantity=order.quantity,
              fill_price=fill_price, price_source=price_source)

    try:
        await publish_notification(
            redis,
            user_id=user.id,
            notification_type=NotificationType.ORDER_FILLED,
            title=f"Ordin paper executat: {order.order_type.upper()} {ticker}",
            body=f"{order.quantity} acțiuni {ticker} la {fill_price:.4f} RON",
        )
    except Exception as exc:
        log_event(logger, "warning", "orders.notification_failed",
                  user_id=user.id, order_id=order.id, ticker=ticker,
                  error=str(exc))

    try:
        await send_trade_confirmation(
            to=user.email,
            user_name=user.full_name or user.email,
            order_id=order.id,
            ticker=ticker,
            order_type=order.order_type,
            quantity=order.quantity,
            fill_price=fill_price,
            is_paper=True,
        )
    except Exception as exc:
        log_event(logger, "warning", "orders.trade_confirmation_failed",
                  user_id=user.id, order_id=order.id, ticker=ticker,
                  error=str(exc))


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    is_paper: bool | None = Query(default=None),
    order_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(Order).where(Order.user_id == current_user.id)
    if is_paper is not None:
        q = q.where(Order.is_paper.is_(is_paper))
    if order_status is not None:
        q = q.where(Order.status == order_status)
    # Tier matrix: free = 30-day order history, premium = full history.
    if current_user.subscription_tier != "premium":
        q = q.where(Order.created_at >= datetime.now(timezone.utc) - timedelta(days=30))
    result = await db.execute(
        q.order_by(Order.created_at.desc()).offset(offset).limit(limit)
    )
    return result.scalars().all()


@router.patch("/{order_id}", response_model=OrderResponse)
async def modify_order(
    order_id: int,
    body: ModifyOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Modify a pending order's price, stop_price, quantity, or validity.

    Only orders in status "pending" can be modified (stop_limit waiting for
    trigger, or live orders not yet matched). Submitted live orders would
    require a GoldRing cancel + re-place flow — currently not implemented.
    """
    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == current_user.id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "order_not_found", "code": 404},
        )
    if order.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "order_not_modifiable",
                "current_status": order.status,
                "code": 409,
            },
        )

    if body.price is not None:
        order.price = body.price
    if body.stop_price is not None:
        order.stop_price = body.stop_price
    if body.quantity is not None:
        order.quantity = body.quantity
    if body.validity is not None:
        order.validity = body.validity

    order.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)

    log_event(logger, "info", "orders.modify_done",
              user_id=current_user.id, order_id=order.id,
              ticker=order.ticker)
    return order


@router.delete("/{order_id}", status_code=status.HTTP_200_OK)
async def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == current_user.id)
    )
    order = result.scalar_one_or_none()
    if not order:
        log_event(logger, "warning", "orders.cancel_rejected",
                  user_id=current_user.id, order_id=order_id,
                  reason="not_found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "order_not_found", "code": 404},
        )

    if order.status not in ("pending", "submitted"):
        log_event(logger, "warning", "orders.cancel_rejected",
                  user_id=current_user.id, order_id=order.id,
                  reason="not_cancellable", current_status=order.status)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "order_not_cancellable", "code": 409, "current_status": order.status},
        )

    if not order.is_paper and order.goldring_order_id:
        api_key = _get_goldring_api_key(current_user)
        try:
            result = await goldring_client.cancel_order(
                api_key=api_key, goldring_order_id=order.goldring_order_id
            )
            await _log_goldring(
                db, user_id=current_user.id, action="cancel_order",
                order_id=order.id, goldring_order_id=order.goldring_order_id,
                response_payload=result, status_code=200,
            )
        except GoldringError as exc:
            await _log_goldring(
                db, user_id=current_user.id, action="cancel_order",
                order_id=order.id, goldring_order_id=order.goldring_order_id,
                status_code=exc.status_code, error_msg=str(exc),
            )
            log_event(logger, "error", "orders.goldring_cancel_failed",
                      user_id=current_user.id, order_id=order.id,
                      goldring_order_id=order.goldring_order_id,
                      error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"error": "goldring_error", "message": str(exc), "code": 502},
            ) from exc

    order.status = "cancelled"
    order.updated_at = datetime.now(timezone.utc)
    await db.commit()

    log_event(logger, "info", "orders.cancel_done",
              user_id=current_user.id, order_id=order.id,
              ticker=order.ticker, is_paper=order.is_paper)

    return {"order_id": order.id, "status": order.status}


@router.get("/{order_id}/confirmation.pdf")
async def download_confirmation_pdf(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """MiFID II trade confirmation PDF — issue #257.

    Available for all filled or cancelled orders owned by the requesting user.
    Returns a PDF binary stream with Content-Disposition: attachment.
    """
    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == current_user.id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "order_not_found", "code": 404},
        )

    from app.services.pdf_confirmation import build_confirmation_pdf

    fill_price = float(order.price) if order.price is not None else None
    exec_date = order.updated_at or order.created_at

    # PDF rendering is sync CPU work — keep it off the event loop.
    pdf_bytes = await asyncio.to_thread(
        build_confirmation_pdf,
        order_id=order.id,
        ticker=order.ticker,
        order_type=order.order_type,
        quantity=order.quantity,
        fill_price=fill_price,
        status=order.status,
        validity=order.validity,
        is_paper=order.is_paper,
        execution_date=exec_date,
        investor_name=current_user.full_name,
        investor_email=current_user.email,
        goldring_order_id=order.goldring_order_id,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="confirmare-ordin-{order.id}.pdf"'
        },
    )


def _get_goldring_api_key(user: User) -> str:
    from app.core.config import settings

    # Per-user key (post-MVP): decrypt Fernet if present.
    if user.goldring_api_key_enc:
        from cryptography.fernet import Fernet
        fernet = Fernet(settings.GOLDRING_ENCRYPTION_KEY.encode())
        return fernet.decrypt(user.goldring_api_key_enc).decode()

    # App-global key (launch path): plain env var.
    # In mock mode the key is never sent to GoldRing, so empty string is fine.
    if settings.GOLDRING_MOCK_MODE:
        return settings.GOLDRING_API_KEY or "mock"

    if not settings.GOLDRING_API_KEY:
        log_event(logger, "error", "orders.goldring_not_configured", user_id=user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "goldring_not_configured", "code": 503},
        )
    return settings.GOLDRING_API_KEY
