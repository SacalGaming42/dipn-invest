"""Portfolio endpoints — issues #12 and #15 (paper trading).

GET  /api/v1/portfolio/holdings               real or paper positions
GET  /api/v1/portfolio/summary                total value + P&L
GET  /api/v1/portfolio/performance            portfolio vs BET timeline (#266)
POST /api/v1/portfolio/paper/reset            wipe the paper portfolio
GET  /api/v1/portfolio/dividends              paginated dividend history (#16)
GET  /api/v1/portfolio/dividends/upcoming     upcoming dividends cross-joined with holdings (#267)
GET  /api/v1/portfolio/dividends/annual-yield 12-month dividend income / portfolio value (#267)
"""
import asyncio
import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis
from app.core.database import get_db
from app.models.company import Company
from app.models.daily_quote import DailyQuote
from app.models.orders import Order
from app.models.portfolio_holdings import PortfolioHolding
from app.models.dividend import Dividend
from app.models.dividend_announcement import DividendAnnouncement
from app.schemas.portfolio import HoldingResponse, PortfolioRisk, PortfolioSummary, SectorSlice, TickerRiskSlice
from app.schemas.common import PaginatedResponse
from app.services import bvb_feed

router = APIRouter(prefix="/portfolio", tags=["portfolio"])
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Performance chart (#266)
# ---------------------------------------------------------------------------

_RANGE_DAYS = {"1D": 1, "1W": 7, "1M": 30, "3M": 90, "1Y": 365, "ALL": 3650}
_PERF_CACHE_TTL = 300  # 5 minutes


async def _portfolio_performance(
    user_id: int,
    is_paper: bool,
    range_key: str,
    include_benchmark: bool,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> dict:
    cache_key = f"portfolio_perf:{user_id}:{is_paper}:{range_key}:{include_benchmark}"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    days = _RANGE_DAYS[range_key]
    cutoff = date.today() - timedelta(days=days)

    result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.user_id == user_id,
            PortfolioHolding.is_paper == is_paper,
        )
    )
    holdings = result.scalars().all()

    if not holdings:
        return {"portfolio": [], "benchmark": []}

    tickers = [h.ticker for h in holdings]
    qty_map = {h.ticker: h.quantity for h in holdings}

    rows = await db.execute(
        select(DailyQuote.ticker_symbol, DailyQuote.date, DailyQuote.close)
        .where(
            DailyQuote.ticker_symbol.in_(tickers),
            DailyQuote.date >= cutoff,
        )
        .order_by(DailyQuote.date.asc())
    )

    price_by_date: dict[date, dict[str, float]] = {}
    for ticker_sym, d, close_val in rows:
        price_by_date.setdefault(d, {})[ticker_sym] = float(close_val)

    portfolio_series = []
    for d in sorted(price_by_date.keys()):
        prices = price_by_date[d]
        value = sum(qty_map.get(t, 0) * prices[t] for t in prices if t in qty_map)
        if value > 0:
            portfolio_series.append({"date": d.isoformat(), "value": round(value, 2)})

    benchmark_series: list[dict] = []
    if include_benchmark:
        bet_rows = await db.execute(
            select(DailyQuote.date, DailyQuote.close)
            .where(
                DailyQuote.ticker_symbol == "BET",
                DailyQuote.date >= cutoff,
            )
            .order_by(DailyQuote.date.asc())
        )
        for d, close_val in bet_rows:
            benchmark_series.append({"date": d.isoformat(), "value": float(close_val)})

    payload = {"portfolio": portfolio_series, "benchmark": benchmark_series}
    await redis.setex(cache_key, _PERF_CACHE_TTL, json.dumps(payload))
    return payload


@router.get("/performance")
async def get_performance(
    range: Annotated[str, Query(pattern="^(1D|1W|1M|3M|1Y|ALL)$")] = "1M",
    is_paper: bool = False,
    include_benchmark: bool = True,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    return await _portfolio_performance(
        current_user.id, is_paper, range, include_benchmark, db, redis
    )


# ---------------------------------------------------------------------------
# Holdings
# ---------------------------------------------------------------------------

@router.get("/holdings", response_model=list[HoldingResponse])
async def get_holdings(
    is_paper: Annotated[bool, Query()] = False,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> list[HoldingResponse]:
    result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.user_id == current_user.id,
            PortfolioHolding.is_paper == is_paper,
        )
    )
    holdings = result.scalars().all()

    # One batched fetch instead of a quote round-trip per holding.
    quote_by_symbol: dict[str, dict] = {}
    if holdings:
        try:
            quotes = await bvb_feed.get_quotes(
                [h.ticker for h in holdings], current_user.subscription_tier, redis, db=db,
            )
            quote_by_symbol = {q["ticker"]: q for q in quotes}
        except Exception:
            logger.warning("portfolio: batched quote fetch failed", exc_info=True)

    response: list[HoldingResponse] = []
    for h in holdings:
        quote = quote_by_symbol.get(h.ticker.upper())
        if quote is not None:
            current_price = quote["last_price"]
            change_pct = quote.get("change_pct", 0.0)
        else:
            current_price = h.avg_buy_price
            change_pct = 0.0

        value = h.quantity * current_price
        cost = h.quantity * h.avg_buy_price
        pnl_pct = ((current_price - h.avg_buy_price) / h.avg_buy_price * 100) if h.avg_buy_price else 0

        response.append(HoldingResponse(
            ticker=h.ticker,
            quantity=h.quantity,
            avg_buy_price=h.avg_buy_price,
            current_price=current_price,
            change_pct=change_pct,
            value=value,
            pnl_pct=pnl_pct,
            is_paper=h.is_paper,
        ))

    return response


@router.get("/summary", response_model=PortfolioSummary)
async def get_summary(
    is_paper: Annotated[bool, Query()] = False,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> PortfolioSummary:
    holdings = await get_holdings(is_paper=is_paper, current_user=current_user, db=db, redis=redis)

    total_value = sum(h.value for h in holdings)
    total_cost = sum(h.quantity * h.avg_buy_price for h in holdings)
    all_time_pnl = total_value - total_cost
    all_time_pnl_pct = (all_time_pnl / total_cost * 100) if total_cost else 0

    day_change_pct = (
        sum(h.value * h.change_pct for h in holdings) / total_value
        if total_value else 0.0
    )

    return PortfolioSummary(
        total_value=total_value,
        total_cost=total_cost,
        day_change_pct=day_change_pct,
        all_time_pnl=all_time_pnl,
        all_time_pnl_pct=all_time_pnl_pct,
        is_paper=is_paper,
    )


# ---------------------------------------------------------------------------
# Portfolio risk
# ---------------------------------------------------------------------------

@router.get("/risk", response_model=PortfolioRisk)
async def get_portfolio_risk(
    is_paper: Annotated[bool, Query()] = False,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> PortfolioRisk:
    import math
    import statistics

    _empty = PortfolioRisk(holdings_count=0, risk_score="necunoscut", total_value=0.0)

    holdings = await get_holdings(is_paper=is_paper, current_user=current_user, db=db, redis=redis)
    if not holdings:
        return _empty

    total_value = sum(h.value for h in holdings)
    if total_value == 0:
        return PortfolioRisk(holdings_count=len(holdings), risk_score="necunoscut", total_value=0.0)

    weights = {h.ticker: h.value / total_value for h in holdings}

    ticker_vols: dict[str, float] = {}
    ticker_dd: dict[str, float] = {}

    # Fetch OHLC for all holdings concurrently. db=None on purpose: an
    # AsyncSession must not be shared across concurrent tasks — each call
    # opens its own short-lived session instead.
    ohlc_results = await asyncio.gather(
        *[
            bvb_feed.get_ohlc(
                h.ticker, timeframe="1M",
                user_tier=current_user.subscription_tier, redis=redis,
            )
            for h in holdings
        ],
        return_exceptions=True,
    )

    for h, candles in zip(holdings, ohlc_results):
        try:
            if isinstance(candles, BaseException):
                raise candles
            closes = [c["close"] for c in candles if c.get("close")]
            if len(closes) >= 4:
                rets = [
                    (closes[i] - closes[i - 1]) / closes[i - 1]
                    for i in range(1, len(closes))
                    if closes[i - 1] != 0
                ]
                ticker_vols[h.ticker] = statistics.stdev(rets) * math.sqrt(252) if len(rets) >= 3 else 0.20
                peak = closes[0]
                max_dd = 0.0
                for c in closes:
                    if c > peak:
                        peak = c
                    dd = (peak - c) / peak if peak > 0 else 0.0
                    if dd > max_dd:
                        max_dd = dd
                ticker_dd[h.ticker] = max_dd
            else:
                ticker_vols[h.ticker] = 0.20
                ticker_dd[h.ticker] = 0.0
        except Exception:
            ticker_vols[h.ticker] = 0.20
            ticker_dd[h.ticker] = 0.0

    port_vol = sum(weights[t] * ticker_vols[t] for t in weights)
    port_var = 1.645 * (port_vol / math.sqrt(252)) * total_value
    port_dd = sum(weights[t] * ticker_dd[t] for t in weights)

    weighted_return = sum(weights[h.ticker] * (h.pnl_pct / 100) for h in holdings)
    sharpe = round((weighted_return - 0.05) / port_vol, 2) if port_vol > 0 else None

    hhi = sum(w ** 2 for w in weights.values())
    port_beta = sum(weights[t] * min(max(ticker_vols[t] / 0.15, 0.1), 3.0) for t in weights)

    if port_vol < 0.15:
        risk_score = "scăzut"
    elif port_vol < 0.30:
        risk_score = "mediu"
    else:
        risk_score = "ridicat"

    contribution = {t: weights[t] * ticker_vols[t] for t in weights}
    top_contributor = max(contribution, key=lambda k: contribution[k]) if contribution else None

    # Sector breakdown — companies table is the source of truth (PR #237 / migration 0018).
    # Tickers without a curated company row (foreign listings, AeRO without enrichment yet)
    # collapse into a single "Alte / Internațional" bucket instead of leaking as "Necunoscut".
    holding_symbols = [h.ticker for h in holdings]
    sector_rows = (
        await db.execute(
            select(Company.ticker, Company.sector).where(Company.ticker.in_(holding_symbols))
        )
    ).all()
    sector_by_ticker = {row.ticker: row.sector for row in sector_rows if row.sector}

    sector_map: dict[str, dict] = {}
    for h in holdings:
        bucket = sector_by_ticker.get(h.ticker) or "Alte / Internațional"
        entry = sector_map.setdefault(bucket, {"value": 0.0, "tickers": []})
        entry["value"] += h.value
        entry["tickers"].append(h.ticker)

    sector_breakdown = sorted(
        [
            SectorSlice(
                sector=s,
                pct=round(v["value"] / total_value * 100, 1),
                value_ron=round(v["value"], 2),
                tickers=v["tickers"],
            )
            for s, v in sector_map.items()
        ],
        key=lambda x: -x.pct,
    )

    per_ticker_risk = sorted(
        [
            TickerRiskSlice(
                ticker=t,
                volatility_annual_pct=round(ticker_vols[t] * 100, 2),
                beta_vs_bet=round(min(max(ticker_vols[t] / 0.15, 0.1), 3.0), 2),
                weight_pct=round(weights[t] * 100, 1),
                contribution_pct=round(contribution[t] / port_vol * 100, 1) if port_vol > 0 else None,
            )
            for t in weights
        ],
        key=lambda x: -(x.contribution_pct or 0),
    )

    return PortfolioRisk(
        holdings_count=len(holdings),
        total_value=round(total_value, 2),
        volatility_annual_pct=round(port_vol * 100, 2),
        var_95_1d=round(port_var, 2),
        sharpe_ratio=sharpe,
        concentration_hhi=round(hhi, 4),
        beta=round(port_beta, 2),
        risk_score=risk_score,
        top_risk_contributor=top_contributor,
        max_drawdown_pct=round(port_dd * 100, 2),
        sector_breakdown=sector_breakdown,
        per_ticker_risk=per_ticker_risk,
    )


# ---------------------------------------------------------------------------
# Paper trading
# ---------------------------------------------------------------------------
# Note: paper buy/sell goes through POST /orders/ (orders.py) with is_paper=true.
# A second endpoint POST /paper/orders used to exist here, but it was never
# called by the frontend (which always used the unified /orders/ path); it has
# been removed to avoid drift. /paper/reset is kept — it's distinct from order
# placement and the Portfolio "Resetează paper" button calls it.

@router.post("/paper/reset", status_code=204)
async def reset_paper_portfolio(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await db.execute(
        delete(PortfolioHolding).where(
            PortfolioHolding.user_id == current_user.id,
            PortfolioHolding.is_paper == True,
        )
    )
    await db.commit()


# ---------------------------------------------------------------------------
# Paper trading stats (#269)
# ---------------------------------------------------------------------------

@router.get("/paper/stats")
async def paper_stats(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    from sqlalchemy import func

    total_trades_result = await db.execute(
        select(func.count()).where(
            Order.user_id == current_user.id,
            Order.is_paper == True,
            Order.status == "filled",
        )
    )
    total_trades = total_trades_result.scalar_one()

    holdings = await get_holdings(is_paper=True, current_user=current_user, db=db, redis=redis)

    winning = [h for h in holdings if h.pnl_pct > 0]
    losing = [h for h in holdings if h.pnl_pct < 0]

    win_rate = (len(winning) / len(holdings) * 100) if holdings else None
    avg_pct_gain = (sum(h.pnl_pct for h in winning) / len(winning)) if winning else None
    avg_pct_loss = (sum(h.pnl_pct for h in losing) / len(losing)) if losing else None

    total_value = sum(h.value for h in holdings)
    total_cost = sum(h.quantity * h.avg_buy_price for h in holdings)
    pnl_pct = ((total_value - total_cost) / total_cost * 100) if total_cost else 0

    conversion_eligible = (
        current_user.kyc_status == "approved"
        and pnl_pct > 10
        and total_trades >= 30
    )

    return {
        "total_trades": total_trades,
        "win_rate": round(win_rate, 1) if win_rate is not None else None,
        "avg_pct_gain": round(avg_pct_gain, 2) if avg_pct_gain is not None else None,
        "avg_pct_loss": round(avg_pct_loss, 2) if avg_pct_loss is not None else None,
        "portfolio_pnl_pct": round(pnl_pct, 2),
        "conversion_eligible": conversion_eligible,
    }


# ---------------------------------------------------------------------------
# Dividends (#16 + #267)
# ---------------------------------------------------------------------------

@router.get("/dividends/upcoming")
async def list_upcoming_dividends(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    today = date.today()

    ann_result = await db.execute(
        select(DividendAnnouncement)
        .where(DividendAnnouncement.ex_dividend_date >= today)
        .order_by(DividendAnnouncement.ex_dividend_date)
    )
    announcements = ann_result.scalars().all()
    if not announcements:
        return []

    tickers = [a.ticker for a in announcements]
    holdings_result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.user_id == current_user.id,
            PortfolioHolding.is_paper == False,
            PortfolioHolding.ticker.in_(tickers),
        )
    )
    holding_map = {h.ticker: h.quantity for h in holdings_result.scalars().all()}

    return [
        {
            "ticker": a.ticker,
            "ex_dividend_date": a.ex_dividend_date.isoformat(),
            "payment_date": a.payment_date.isoformat() if a.payment_date else None,
            "amount_per_share": a.amount_per_share,
            "currency": a.currency,
            "quantity_held": holding_map.get(a.ticker, 0),
            "estimated_total": round(holding_map.get(a.ticker, 0) * a.amount_per_share, 2),
        }
        for a in announcements
    ]


@router.get("/dividends/annual-yield")
async def annual_dividend_yield(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    from datetime import datetime, timezone
    from sqlalchemy import func

    cutoff = datetime.now(timezone.utc) - timedelta(days=365)
    income_result = await db.execute(
        select(func.coalesce(func.sum(Dividend.amount), 0.0)).where(
            Dividend.user_id == current_user.id,
            Dividend.received_at >= cutoff,
        )
    )
    annual_income = float(income_result.scalar_one())

    holdings = await get_holdings(is_paper=False, current_user=current_user, db=db, redis=redis)
    total_value = sum(h.value for h in holdings)

    yield_pct = (annual_income / total_value * 100) if total_value > 0 else 0.0
    return {
        "annual_income_ron": round(annual_income, 2),
        "portfolio_value_ron": round(total_value, 2),
        "yield_pct": round(yield_pct, 2),
    }


@router.get("/dividends", response_model=PaginatedResponse)
async def list_dividends(
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse:
    from sqlalchemy import func

    total_result = await db.execute(
        select(func.count()).where(Dividend.user_id == current_user.id)
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(Dividend)
        .where(Dividend.user_id == current_user.id)
        .order_by(Dividend.received_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = [
        {
            "id": d.id,
            "ticker": d.ticker,
            "amount": d.amount,
            "received_at": d.received_at.isoformat(),
            "ex_date": d.ex_date.isoformat() if d.ex_date else None,
        }
        for d in result.scalars().all()
    ]

    return PaginatedResponse(items=items, total=total, page=page, per_page=per_page)
