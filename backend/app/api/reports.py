"""Reports endpoint — issue #20.

GET /api/v1/reports/activity?from=YYYY-MM-DD&to=YYYY-MM-DD&format=json|csv
  - Orders executed in the period
  - Dividends received in the period
  - P&L summary per ticker (realized + dividends)
"""
import csv
import io
from datetime import date, datetime, timezone
from typing import Annotated, Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis
from app.core.database import get_db
from app.models.dividend import Dividend
from app.models.orders import Order
from app.services import bvb_feed

router = APIRouter(prefix="/reports", tags=["reports"])


def _dt_range(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    start = datetime(from_date.year, from_date.month, from_date.day, tzinfo=timezone.utc)
    end = datetime(to_date.year, to_date.month, to_date.day, 23, 59, 59, tzinfo=timezone.utc)
    return start, end


async def _build_report(
    user_id: int,
    from_date: date,
    to_date: date,
    db: AsyncSession,
    redis: aioredis.Redis,
    user_tier: str,
    is_paper: bool | None = None,
) -> dict[str, Any]:
    start, end = _dt_range(from_date, to_date)

    # Orders in period — filterable by paper/live so the P&L numbers aren't a
    # blend of simulated and real fills in one activity statement.
    orders_q = select(Order).where(
        Order.user_id == user_id,
        Order.status == "filled",
        Order.created_at >= start,
        Order.created_at <= end,
    )
    if is_paper is not None:
        orders_q = orders_q.where(Order.is_paper.is_(is_paper))
    orders_result = await db.execute(orders_q.order_by(Order.created_at))
    orders = orders_result.scalars().all()

    # Dividends in period
    divs_result = await db.execute(
        select(Dividend).where(
            Dividend.user_id == user_id,
            Dividend.received_at >= start,
            Dividend.received_at <= end,
        ).order_by(Dividend.received_at)
    )
    dividends = divs_result.scalars().all()

    # P&L per ticker: sum up buy cost vs sell proceeds
    pnl_map: dict[str, dict[str, Any]] = {}
    for o in orders:
        t = o.ticker
        if t not in pnl_map:
            pnl_map[t] = {"ticker": t, "buy_qty": 0, "buy_cost": 0.0, "sell_qty": 0, "sell_proceeds": 0.0, "dividends": 0.0}
        fill_price = float(o.price or 0)
        if o.order_type == "buy":
            pnl_map[t]["buy_qty"] += o.quantity
            pnl_map[t]["buy_cost"] += o.quantity * fill_price
        else:
            pnl_map[t]["sell_qty"] += o.quantity
            pnl_map[t]["sell_proceeds"] += o.quantity * fill_price

    for d in dividends:
        t = d.ticker
        if t not in pnl_map:
            pnl_map[t] = {"ticker": t, "buy_qty": 0, "buy_cost": 0.0, "sell_qty": 0, "sell_proceeds": 0.0, "dividends": 0.0}
        pnl_map[t]["dividends"] += float(d.amount)

    # Enrich with current price for unrealized P&L on remaining qty
    for t, entry in pnl_map.items():
        try:
            quote = await bvb_feed.get_quote(t, user_tier, redis)
            entry["current_price"] = quote["last_price"]
        except Exception:
            entry["current_price"] = 0.0
        avg_cost = entry["buy_cost"] / entry["buy_qty"] if entry["buy_qty"] else 0
        remaining_qty = entry["buy_qty"] - entry["sell_qty"]
        realized_pnl = entry["sell_proceeds"] - avg_cost * entry["sell_qty"]
        unrealized_pnl = remaining_qty * entry["current_price"] - avg_cost * remaining_qty
        entry["realized_pnl"] = round(realized_pnl, 2)
        entry["unrealized_pnl"] = round(unrealized_pnl, 2)
        entry["total_pnl"] = round(entry["realized_pnl"] + entry["unrealized_pnl"] + entry["dividends"], 2)

    return {
        "period": {"from": str(from_date), "to": str(to_date)},
        "orders": [
            {
                "id": o.id,
                "ticker": o.ticker,
                "type": o.order_type,
                "quantity": o.quantity,
                "price": float(o.price or 0),
                "total": o.quantity * float(o.price or 0),
                "is_paper": o.is_paper,
                "executed_at": o.created_at.isoformat(),
            }
            for o in orders
        ],
        "dividends": [
            {
                "ticker": d.ticker,
                "amount": float(d.amount),
                "received_at": d.received_at.isoformat(),
            }
            for d in dividends
        ],
        "pnl_by_ticker": list(pnl_map.values()),
        "totals": {
            "orders_count": len(orders),
            "dividends_total": round(sum(float(d.amount) for d in dividends), 2),
            "total_pnl": round(sum(e["total_pnl"] for e in pnl_map.values()), 2),
        },
    }


@router.get("/activity")
async def activity_report(
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date | None, Query(alias="to")] = None,
    fmt: Annotated[str, Query(alias="format", pattern="^(json|csv)$")] = "json",
    is_paper: Annotated[bool | None, Query()] = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    if to_date is None:
        to_date = date.today()

    report = await _build_report(
        current_user.id, from_date, to_date, db, redis,
        current_user.subscription_tier, is_paper=is_paper,
    )

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)

        writer.writerow(["# DIPN Invest — Raport activitate", f"{from_date} — {to_date}"])
        writer.writerow([])
        writer.writerow(["ORDINE EXECUTATE"])
        writer.writerow(["ID", "Ticker", "Tip", "Cantitate", "Preț", "Total RON", "Paper", "Data"])
        for o in report["orders"]:
            writer.writerow([
                o["id"], o["ticker"], o["type"], o["quantity"],
                o["price"], o["total"], o["is_paper"], o["executed_at"],
            ])

        writer.writerow([])
        writer.writerow(["DIVIDENDE"])
        writer.writerow(["Ticker", "Sumă RON", "Data primirii"])
        for d in report["dividends"]:
            writer.writerow([d["ticker"], d["amount"], d["received_at"]])

        writer.writerow([])
        writer.writerow(["P&L PE TICKER"])
        writer.writerow(["Ticker", "Cant. cump.", "Cost total RON", "P&L realizat RON", "P&L nerealizat RON", "Dividende RON", "P&L total RON"])
        for e in report["pnl_by_ticker"]:
            writer.writerow([
                e["ticker"], e["buy_qty"], round(e["buy_cost"], 2),
                e["realized_pnl"], e["unrealized_pnl"], e["dividends"], e["total_pnl"],
            ])

        writer.writerow([])
        t = report["totals"]
        writer.writerow(["TOTAL", "", "", "", "", "", t["total_pnl"]])

        buf.seek(0)
        filename = f"dipn-raport-{from_date}-{to_date}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return report
