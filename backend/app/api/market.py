"""Market data endpoints — issue #10 / #21 / #27a / #259 / #260.

GET /api/v1/market/tickers                           list all BVB tickers
GET /api/v1/market/tickers/{symbol}                  OHLC detail for charting
GET /api/v1/market/tickers/{symbol}/indicators       RSI / MACD / SMA technical indicators
GET /api/v1/market/tickers/{symbol}/risk             risk metrics for a ticker
GET /api/v1/market/session-status                    BVB open/closed/pre-market state
GET /api/v1/market/indices                           BET / BET-FI / BET-NG indices
GET /api/v1/market/movers?direction=up|down&limit=5  top gainers / losers
GET /api/v1/market/companies/{ticker}                company info (issue #27a)
GET /api/v1/market/discover/by-index?index=BET       tickers in a BVB index  (#259)
GET /api/v1/market/discover/by-sector?sector=...     tickers in a sector     (#259)
GET /api/v1/market/screen                            stock screener           (#260)
"""
import logging
import math
import statistics
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Annotated, Any
from zoneinfo import ZoneInfo

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis
from app.core.config import settings
from app.core.database import get_db
from app.schemas.market import (
    CompanyResponse,
    QuoteDetailResponse,
    QuoteResponse,
    QuotesResponse,
    SessionStatusResponse,
)
from app.services import bvb_feed
from app.services.market_calendar import holiday_name, non_trading_days

router = APIRouter(prefix="/market", tags=["market"])
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Risk calculation helpers
# ---------------------------------------------------------------------------

def _daily_returns(closes: list[float]) -> list[float]:
    return [
        (closes[i] - closes[i - 1]) / closes[i - 1]
        for i in range(1, len(closes))
        if closes[i - 1] != 0
    ]


def _annualized_vol(returns: list[float]) -> float | None:
    if len(returns) < 3:
        return None
    return statistics.stdev(returns) * math.sqrt(252)


def _var_95_1d(returns: list[float], last_price: float) -> float | None:
    if len(returns) < 3:
        return None
    return 1.645 * statistics.stdev(returns) * last_price


def _max_drawdown(closes: list[float]) -> float | None:
    if len(closes) < 2:
        return None
    peak = closes[0]
    max_dd = 0.0
    for c in closes[1:]:
        if c > peak:
            peak = c
        if peak > 0:
            dd = (peak - c) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd * 100


def _beta(vol_annual: float | None) -> float | None:
    if vol_annual is None:
        return None
    # Simplified: beta = ticker_vol / BET_vol, assuming BET annualized vol ~15%
    return round(min(max(vol_annual / 0.15, 0.1), 3.0), 2)


def _risk_label(vol_annual: float | None) -> str:
    if vol_annual is None:
        return "necunoscut"
    if vol_annual < 0.20:
        return "scăzut"
    if vol_annual < 0.40:
        return "mediu"
    return "ridicat"

_BUCHAREST = ZoneInfo("Europe/Bucharest")
_OPEN = dtime(9, 45)
_CLOSE = dtime(17, 55)
_PRE = dtime(9, 0)


def _is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and holiday_name(d) is None


def _next_trading_open(from_date: date) -> datetime:
    """Return the next trading day market open (09:45 Bucharest) on or after from_date."""
    d = from_date
    while not _is_trading_day(d):
        d += timedelta(days=1)
    return datetime.combine(d, _OPEN, tzinfo=_BUCHAREST)


def _bvb_session() -> tuple[str, str, str, str | None]:
    now = datetime.now(_BUCHAREST)
    t = now.time().replace(tzinfo=None)
    today = now.date()
    is_weekday = now.weekday() < 5
    hol = holiday_name(today)

    if is_weekday and hol is None and _OPEN <= t < _CLOSE:
        state = "open"
        next_close_dt = datetime.combine(today, _CLOSE, tzinfo=_BUCHAREST)
        next_open_dt = _next_trading_open(today + timedelta(days=1))
    elif is_weekday and hol is None and _PRE <= t < _OPEN:
        state = "pre-market"
        next_open_dt = datetime.combine(today, _OPEN, tzinfo=_BUCHAREST)
        next_close_dt = datetime.combine(today, _CLOSE, tzinfo=_BUCHAREST)
    else:
        state = "closed"
        if is_weekday and hol is None and t < _PRE:
            next_open_dt = datetime.combine(today, _OPEN, tzinfo=_BUCHAREST)
            next_close_dt = datetime.combine(today, _CLOSE, tzinfo=_BUCHAREST)
        else:
            next_open_dt = _next_trading_open(today + timedelta(days=1))
            next_close_dt = datetime.combine(next_open_dt.date(), _CLOSE, tzinfo=_BUCHAREST)

    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return (
        state,
        next_open_dt.astimezone(timezone.utc).strftime(fmt),
        next_close_dt.astimezone(timezone.utc).strftime(fmt),
        hol,
    )


@router.get("/tickers", response_model=QuotesResponse)
async def list_tickers(
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> QuotesResponse:
    symbols = await bvb_feed.list_tickers(db)
    quotes = await bvb_feed.get_quotes(
        symbols,
        user_tier=current_user.subscription_tier,
        redis=redis,
        db=db,
    )
    return QuotesResponse(items=[QuoteResponse(**q) for q in quotes])


@router.get("/tickers/{symbol}", response_model=QuoteDetailResponse)
async def get_ticker(
    symbol: str,
    timeframe: Annotated[str, Query(pattern="^(1D|1W|1M|3M|6M|1Y|ALL)$")] = "1M",
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> QuoteDetailResponse:
    try:
        quote = await bvb_feed.get_quote(
            symbol,
            user_tier=current_user.subscription_tier,
            redis=redis,
            db=db,
        )
    except Exception:
        raise HTTPException(status_code=404, detail={"error": "ticker_not_found", "code": "TICKER_404"})

    try:
        candles = await bvb_feed.get_ohlc(
            symbol,
            timeframe=timeframe,
            user_tier=current_user.subscription_tier,
            redis=redis,
            db=db,
        )
    except Exception:
        candles = []

    return QuoteDetailResponse(**quote, candles=candles)


@router.get("/tickers/{symbol}/risk")
async def get_ticker_risk(
    symbol: str,
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        quote = await bvb_feed.get_quote(
            symbol, user_tier=current_user.subscription_tier, redis=redis, db=db,
        )
    except Exception:
        raise HTTPException(status_code=404, detail={"error": "ticker_not_found", "code": "TICKER_404"})

    try:
        candles = await bvb_feed.get_ohlc(
            symbol, timeframe="1M", user_tier=current_user.subscription_tier, redis=redis, db=db,
        )
    except Exception:
        candles = []

    closes = [c["close"] for c in candles if c.get("close")]
    returns = _daily_returns(closes)
    vol = _annualized_vol(returns)

    return {
        "ticker": symbol.upper(),
        "volatility_annual_pct": round(vol * 100, 2) if vol is not None else None,
        "var_95_1d": round(_var_95_1d(returns, quote["last_price"]), 2) if vol is not None else None,
        "max_drawdown_pct": round(_max_drawdown(closes), 2) if closes else None,
        "beta": _beta(vol),
        "risk_score": _risk_label(vol),
        "candles_used": len(closes),
    }


@router.get("/session-status", response_model=SessionStatusResponse)
async def session_status(
    current_user=Depends(get_current_user),
) -> SessionStatusResponse:
    state, next_open, next_close, hol = _bvb_session()
    return SessionStatusResponse(state=state, next_open=next_open, next_close=next_close, holiday_name=hol)


@router.get("/data-freshness")
async def data_freshness(
    redis: aioredis.Redis = Depends(get_redis),
) -> dict[str, Any]:
    """How fresh is the market-data surface.

    Returns the timestamp of the last successful intra-day scrape +
    a `source` label the frontend uses to switch the Masthead pill
    between "Updated at HH:MM" (fresh scrape) and "delayed 15min"
    (cold fallback). No auth — the Masthead is visible on every page,
    including the public marketing surfaces."""
    last_run_iso: str | None = None
    try:
        last_run_iso = await redis.get("bvb:scrape:last_run")
    except Exception:
        # Redis blip — pretend we're stale, the UI will show the
        # generic delayed-15min text.
        last_run_iso = None

    if settings.DEMO_MODE:
        return {
            "last_updated_at": last_run_iso,
            "source": "demo",
            "delay_minutes": None,
        }

    if not last_run_iso:
        # No scrape has run (yet, or the loop is paused). Fall back
        # to EOD freshness — the chart still works, just no live tick.
        return {
            "last_updated_at": None,
            "source": "eod",
            "delay_minutes": None,
        }

    # If the scrape ran but it's >2h ago we're effectively on EOD too.
    try:
        ts = datetime.fromisoformat(last_run_iso)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - ts).total_seconds()
        if age > 7200:
            return {
                "last_updated_at": last_run_iso,
                "source": "eod",
                "delay_minutes": None,
            }
    except ValueError:
        return {
            "last_updated_at": None,
            "source": "eod",
            "delay_minutes": None,
        }

    return {
        "last_updated_at": last_run_iso,
        "source": "bvb_scrape",
        "delay_minutes": 15,
    }


@router.get("/calendar")
async def market_calendar(
    year: Annotated[int, Query(ge=2024, le=2030)] = 2026,
    current_user=Depends(get_current_user),
) -> list[dict]:
    return non_trading_days(year)


# ---------------------------------------------------------------------------
# Market index — BET (synthetic; aggregates the blue-chip basket)
# ---------------------------------------------------------------------------

@router.get("/index/{name}", response_model=QuoteDetailResponse)
async def get_market_index(
    name: str,
    timeframe: Annotated[str, Query(pattern="^(1D|1W|1M|3M|6M|1Y|ALL)$")] = "1M",
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuoteDetailResponse:
    """Synthetic BVB market index. Currently only BET is supported — extends
    to BET-FI / BET-NG / etc. cleanly by adding more baskets in
    `market_index.py`. Reuses the QuoteDetailResponse shape so the chart
    components don't need a special branch."""
    upper = name.upper()
    if upper != "BET":
        raise HTTPException(
            status_code=404,
            detail={"error": "index_not_supported", "code": "INDEX_404", "supported": ["BET"]},
        )

    from app.services.market_index import get_bet_index_payload
    payload = await get_bet_index_payload(db, timeframe)
    return QuoteDetailResponse(**payload)


# ---------------------------------------------------------------------------
# Helpers for technical indicators (#21)
# ---------------------------------------------------------------------------

def _sma(closes: list[float], period: int) -> float | None:
    if len(closes) < period:
        return None
    return round(sum(closes[-period:]) / period, 4)


def _ema(prices: list[float], period: int) -> list[float]:
    if len(prices) < period:
        return []
    k = 2.0 / (period + 1)
    result = [sum(prices[:period]) / period]
    for p in prices[period:]:
        result.append(p * k + result[-1] * (1 - k))
    return result


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(c, 0) for c in changes[-period:]]
    losses = [abs(min(c, 0)) for c in changes[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    return round(100 - 100 / (1 + avg_gain / avg_loss), 2)


def _macd(closes: list[float]) -> dict | None:
    if len(closes) < 26:
        return None
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    macd_line = [e12 - e26 for e12, e26 in zip(ema12[-len(ema26):], ema26)]
    if len(macd_line) < 9:
        return None
    signal = _ema(macd_line, 9)
    histogram = macd_line[-1] - signal[-1]
    return {
        "macd": round(macd_line[-1], 4),
        "signal": round(signal[-1], 4),
        "histogram": round(histogram, 4),
    }


# ---------------------------------------------------------------------------
# Indicators endpoint (#21)
# ---------------------------------------------------------------------------

@router.get("/tickers/{symbol}/indicators")
async def get_indicators(
    symbol: str,
    timeframe: Annotated[str, Query(pattern="^(1D|1W|1M|3M|6M|1Y|ALL)$")] = "1M",
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        candles = await bvb_feed.get_ohlc(
            symbol, timeframe=timeframe, user_tier=current_user.subscription_tier, redis=redis, db=db,
        )
    except Exception:
        candles = []

    closes = [c["close"] for c in candles if c.get("close")]

    return {
        "ticker": symbol.upper(),
        "timeframe": timeframe,
        "candles_used": len(closes),
        "sma_20": _sma(closes, 20),
        "sma_50": _sma(closes, 50),
        "sma_200": _sma(closes, 200),
        "rsi_14": _rsi(closes),
        "macd": _macd(closes),
    }


# ---------------------------------------------------------------------------
# Indices (#21) — BET / BET-FI / BET-NG
# ---------------------------------------------------------------------------

_MOCK_INDICES = [
    {"symbol": "BET", "name": "BET — Indicele principal BVB", "value": 18_420.50, "change_pct": 0.62, "ytd_pct": 8.4},
    {"symbol": "BET-FI", "name": "BET-FI — Fonduri de investiții", "value": 62_105.00, "change_pct": -0.18, "ytd_pct": 5.1},
    {"symbol": "BET-NG", "name": "BET-NG — Energie & utilități", "value": 1_284.30, "change_pct": 1.05, "ytd_pct": 11.2},
]


@router.get("/indices")
async def list_indices(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Derive BET from the same synthetic basket /market/index/BET serves —
    # otherwise the two endpoints contradict each other on the same page.
    # BET-FI / BET-NG stay mock until a licensed feed exists.
    items = list(_MOCK_INDICES)
    source = "mock"
    try:
        from app.services.market_index import get_bet_index_payload
        payload = await get_bet_index_payload(db, "1M")
        if payload.get("last_price"):
            items[0] = {
                "symbol": "BET",
                "name": _MOCK_INDICES[0]["name"],
                "value": payload["last_price"],
                "change_pct": payload["change_pct"],
                "ytd_pct": _MOCK_INDICES[0]["ytd_pct"],
            }
            source = "synthetic"
    except Exception:
        logger.warning("indices: BET synthetic compute failed, serving mock", exc_info=True)
    return {"items": items, "source": source}


# ---------------------------------------------------------------------------
# Top movers (#21)
# ---------------------------------------------------------------------------

@router.get("/movers")
async def top_movers(
    direction: Annotated[str, Query(pattern="^(up|down)$")] = "up",
    limit: Annotated[int, Query(ge=1, le=15)] = 5,
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict:
    symbols = await bvb_feed.list_tickers(db)
    quotes = await bvb_feed.get_quotes(
        symbols,
        user_tier=current_user.subscription_tier,
        redis=redis,
        db=db,
    )
    reverse = direction == "up"
    sorted_quotes = sorted(quotes, key=lambda q: q.get("change_pct", 0), reverse=reverse)
    return {"direction": direction, "items": sorted_quotes[:limit]}


# ---------------------------------------------------------------------------
# Company info (#27a)
# ---------------------------------------------------------------------------

def _company_to_response(c) -> CompanyResponse:
    """Coerce a `Company` ORM row to the wire schema. Decimals → floats so
    JSON serialization doesn't trip; nulls stay null."""
    return CompanyResponse(
        ticker=c.ticker,
        name=c.name,
        sector=c.sector,
        industry=c.industry,
        description=c.description,
        founded_year=c.founded_year,
        headquarters=c.headquarters,
        employees=c.employees,
        ceo_name=c.ceo_name,
        website=c.website,
        phone=c.phone,
        isin=c.isin,
        fiscal_year_end=c.fiscal_year_end,
        bvb_profile_url=c.bvb_profile_url,
        shares_outstanding=c.shares_outstanding,
        pe_ratio=float(c.pe_ratio) if c.pe_ratio is not None else None,
        eps_ttm=float(c.eps_ttm) if c.eps_ttm is not None else None,
        dividend_yield_pct=float(c.dividend_yield_pct) if c.dividend_yield_pct is not None else None,
        revenue_ttm=c.revenue_ttm,
        net_income_ttm=c.net_income_ttm,
        market_cap=c.market_cap,
        week_52_high=float(c.week_52_high) if c.week_52_high is not None else None,
        week_52_low=float(c.week_52_low) if c.week_52_low is not None else None,
        avg_volume_3m=c.avg_volume_3m,
        beta_to_bet=float(c.beta_to_bet) if c.beta_to_bet is not None else None,
        description_source=c.description_source,
        is_ai_generated=c.is_ai_generated,
        last_refreshed_at=c.last_refreshed_at.isoformat() if c.last_refreshed_at else None,
    )


@router.get("/companies/{ticker}", response_model=CompanyResponse)
async def get_company(
    ticker: str,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompanyResponse:
    """Return the company profile. Reads from the DB; if the row is missing
    but the ticker exists in `tickers`, generates one on-demand via Gemini
    and persists it. If Gemini is unavailable, returns a stats-only row so
    the frontend can still render the page."""
    from sqlalchemy import select as _select
    from app.models.company import Company
    from app.models.ticker import Ticker

    symbol = ticker.upper()

    company = (
        await db.execute(_select(Company).where(Company.ticker == symbol))
    ).scalar_one_or_none()
    if company is not None:
        return _company_to_response(company)

    # No company row yet. Confirm the ticker is something we recognise
    # (catalog) before paying for a Gemini call — protects against a
    # scripted scan that requests random symbols.
    ticker_row = (
        await db.execute(_select(Ticker).where(Ticker.symbol == symbol))
    ).scalar_one_or_none()
    if ticker_row is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "company_not_found", "code": "COMPANY_404"},
        )

    # Fire the on-demand generation. Returns None on Gemini failure (no key,
    # quota, etc.) — we still persist a skeleton row so subsequent reads
    # don't re-hit Gemini for the same miss, and the daily refresh job will
    # try to fill it in later.
    from app.services import company_info_generator
    from app.services.company_stats_computer import compute_stats
    from datetime import datetime, timezone as _tz

    info = await company_info_generator.generate(
        ticker_row.symbol, ticker_row.name, ticker_row.market, is_etf=ticker_row.is_etf
    )
    is_ai = info is not None and info.description is not None

    new_company = Company(
        ticker=symbol,
        name=ticker_row.name,
        description_source="gemini" if is_ai else "manual",
        is_ai_generated=is_ai,
        last_refreshed_at=datetime.now(_tz.utc),
    )
    if info is not None:
        for field in (
            "sector",
            "industry",
            "description",
            "founded_year",
            "headquarters",
            "employees",
            "ceo_name",
            "website",
            "phone",
            "isin",
            "fiscal_year_end",
            "shares_outstanding",
            "pe_ratio",
            "eps_ttm",
            "dividend_yield_pct",
            "revenue_ttm",
            "net_income_ttm",
        ):
            v = getattr(info, field, None)
            if v is not None:
                setattr(new_company, field, v)

    # Compute trading stats inline so the first render isn't stats-blank.
    stats = await compute_stats(db, symbol, new_company.shares_outstanding)
    new_company.market_cap = stats.market_cap
    new_company.week_52_high = stats.week_52_high
    new_company.week_52_low = stats.week_52_low
    new_company.avg_volume_3m = stats.avg_volume_3m
    if stats.beta_to_bet is not None:
        from decimal import Decimal as _D
        new_company.beta_to_bet = _D(f"{stats.beta_to_bet:.4f}")

    db.add(new_company)
    try:
        await db.commit()
    except IntegrityError:
        # Two concurrent first-views of the same ticker both passed the
        # existence check and both generated; the loser of the unique-ticker
        # race re-reads the winner's row instead of 500ing.
        await db.rollback()
        company = (
            await db.execute(_select(Company).where(Company.ticker == symbol))
        ).scalar_one_or_none()
        if company is None:
            raise
        return _company_to_response(company)
    await db.refresh(new_company)
    return _company_to_response(new_company)


# ---------------------------------------------------------------------------
# Financials (#274)
# ---------------------------------------------------------------------------

@router.get("/tickers/{symbol}/financials")
async def get_ticker_financials(
    symbol: str,
    period: Annotated[str, Query(pattern="^(annual|quarterly)$")] = "annual",
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from sqlalchemy import select as _select
    from app.models.ticker_financials import (
        AnalystEstimate,
        TickerBalanceSheet,
        TickerCashflow,
        TickerFinancials,
    )

    ticker = symbol.upper()

    inc_rows = (await db.execute(
        _select(TickerFinancials)
        .where(TickerFinancials.ticker == ticker, TickerFinancials.period_type == period)
        .order_by(TickerFinancials.period_label)
    )).scalars().all()

    bs_rows = (await db.execute(
        _select(TickerBalanceSheet)
        .where(TickerBalanceSheet.ticker == ticker, TickerBalanceSheet.period_type == period)
        .order_by(TickerBalanceSheet.period_label)
    )).scalars().all()

    cf_rows = (await db.execute(
        _select(TickerCashflow)
        .where(TickerCashflow.ticker == ticker, TickerCashflow.period_type == period)
        .order_by(TickerCashflow.period_label)
    )).scalars().all()

    analyst = (await db.execute(
        _select(AnalystEstimate).where(AnalystEstimate.ticker == ticker)
    )).scalars().first()

    return {
        "income_statement": [
            {
                "period": r.period_label,
                "revenue": r.revenue,
                "ebitda": r.ebitda,
                "net_profit": r.net_profit,
                "eps": r.eps,
            }
            for r in inc_rows
        ],
        "balance_sheet": [
            {
                "period": r.period_label,
                "total_assets": r.total_assets,
                "total_liabilities": r.total_liabilities,
                "equity": r.equity,
                "cash": r.cash,
            }
            for r in bs_rows
        ],
        "cash_flow": [
            {
                "period": r.period_label,
                "operating_cf": r.operating_cf,
                "investing_cf": r.investing_cf,
                "financing_cf": r.financing_cf,
                "free_cf": r.free_cf,
            }
            for r in cf_rows
        ],
        "analyst": {
            "target_price": analyst.target_price,
            "consensus": analyst.consensus,
            "buy_count": analyst.buy_count,
            "hold_count": analyst.hold_count,
            "sell_count": analyst.sell_count,
            "updated_at": analyst.updated_at.isoformat() if analyst.updated_at else None,
        } if analyst else None,
    }


# ---------------------------------------------------------------------------
# Discovery by index / sector (#259)
# ---------------------------------------------------------------------------

# Static BVB index compositions — updated to 2024 constituents.
# In a future iteration these can be seeded into a DB table and managed via admin.
_INDEX_COMPOSITIONS: dict[str, list[str]] = {
    "BET": [
        "TLV", "SNP", "BRD", "TGN", "SNN", "FP", "EL", "H2O", "ONE", "DIGI",
        "AQ", "SFG", "TRP", "M", "ATB", "WINE", "COTE", "BVB", "TRANSP", "ALR",
    ],
    "BET-Plus": [
        "TLV", "SNP", "BRD", "TGN", "SNN", "FP", "EL", "H2O", "ONE", "DIGI",
        "AQ", "SFG", "TRP", "M", "ATB", "WINE", "COTE", "BVB", "TRANSP", "ALR",
        "CEON", "SNG", "AROBS", "MPN", "ROCE", "NUCL", "TEL", "OIL", "SFO", "EVER",
    ],
    "BET-BK": [
        "TLV", "SNP", "BRD", "TGN", "SNN", "FP", "EL", "H2O", "ONE", "DIGI",
        "SFG", "AQ", "ATB", "M", "WINE",
    ],
    "BET-TR": [
        "TLV", "SNP", "BRD", "TGN", "SNN", "FP", "EL", "H2O", "ONE", "DIGI",
        "AQ", "SFG", "TRP", "M", "ATB", "WINE", "COTE", "BVB", "TRANSP", "ALR",
    ],
    "BET-NG": ["SNP", "TGN", "SNG", "OIL", "EL", "H2O"],
    "BET-FI": ["SIF1", "SIF2", "SIF3", "SIF4", "SIF5", "EVER", "FP"],
}

_KNOWN_INDICES = list(_INDEX_COMPOSITIONS.keys())


@router.get("/discover/by-index")
async def discover_by_index(
    index: Annotated[str, Query(description="BVB index name, e.g. BET")] = "BET",
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict:
    upper = index.upper()
    if upper not in _INDEX_COMPOSITIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "unknown_index",
                "code": "INDEX_UNKNOWN",
                "available": _KNOWN_INDICES,
            },
        )

    symbols = _INDEX_COMPOSITIONS[upper]
    quotes = await bvb_feed.get_quotes(
        symbols,
        user_tier=current_user.subscription_tier,
        redis=redis,
        db=db,
    )
    return {
        "index": upper,
        "constituents": len(symbols),
        "items": [QuoteResponse(**q).model_dump() for q in quotes],
    }


@router.get("/discover/by-sector")
async def discover_by_sector(
    sector: Annotated[str | None, Query(description="Sector name; omit to list available sectors")] = None,
    current_user=Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from sqlalchemy import select as _select
    from app.models.company import Company as _Company

    # List available sectors when no filter given
    if not sector:
        rows = (await db.execute(
            _select(_Company.sector).where(_Company.sector.isnot(None)).distinct()
        )).scalars().all()
        return {"sectors": sorted(r for r in rows if r)}

    company_rows = (await db.execute(
        _select(_Company).where(_Company.sector == sector)
    )).scalars().all()

    if not company_rows:
        raise HTTPException(
            status_code=404,
            detail={"error": "sector_not_found", "code": "SECTOR_404"},
        )

    symbols = [c.ticker for c in company_rows]
    quotes = await bvb_feed.get_quotes(
        symbols,
        user_tier=current_user.subscription_tier,
        redis=redis,
        db=db,
    )
    return {
        "sector": sector,
        "count": len(symbols),
        "items": [QuoteResponse(**q).model_dump() for q in quotes],
    }


# ---------------------------------------------------------------------------
# Stock screener (#260)
# ---------------------------------------------------------------------------

@router.get("/screen")
async def screen_stocks(
    market_cap_min: Annotated[int | None, Query(ge=0)] = None,
    market_cap_max: Annotated[int | None, Query(ge=0)] = None,
    pe_min: Annotated[float | None, Query(ge=0)] = None,
    pe_max: Annotated[float | None, Query(ge=0)] = None,
    div_yield_min: Annotated[float | None, Query(ge=0)] = None,
    div_yield_max: Annotated[float | None, Query(ge=0)] = None,
    volume_min: Annotated[int | None, Query(ge=0)] = None,
    sector: Annotated[str | None, Query()] = None,
    sort_by: Annotated[str, Query(pattern="^(market_cap|pe_ratio|dividend_yield_pct|avg_volume_3m|name)$")] = "market_cap",
    sort_dir: Annotated[str, Query(pattern="^(asc|desc)$")] = "desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from sqlalchemy import select as _select, asc, desc, func
    from app.models.company import Company as _Company

    q = _select(_Company)

    if market_cap_min is not None:
        q = q.where(_Company.market_cap >= market_cap_min)
    if market_cap_max is not None:
        q = q.where(_Company.market_cap <= market_cap_max)
    if pe_min is not None:
        q = q.where(_Company.pe_ratio >= pe_min)
    if pe_max is not None:
        q = q.where(_Company.pe_ratio <= pe_max)
    if div_yield_min is not None:
        q = q.where(_Company.dividend_yield_pct >= div_yield_min)
    if div_yield_max is not None:
        q = q.where(_Company.dividend_yield_pct <= div_yield_max)
    if volume_min is not None:
        q = q.where(_Company.avg_volume_3m >= volume_min)
    if sector:
        q = q.where(_Company.sector == sector)

    col_map = {
        "market_cap": _Company.market_cap,
        "pe_ratio": _Company.pe_ratio,
        "dividend_yield_pct": _Company.dividend_yield_pct,
        "avg_volume_3m": _Company.avg_volume_3m,
        "name": _Company.name,
    }
    order_col = col_map[sort_by]
    q = q.order_by(desc(order_col) if sort_dir == "desc" else asc(order_col))

    total = (await db.execute(
        _select(func.count()).select_from(q.order_by(None).subquery())
    )).scalar_one()
    page_rows = (await db.execute(q.offset(offset).limit(limit))).scalars().all()

    items = [
        {
            "ticker": c.ticker,
            "name": c.name,
            "sector": c.sector,
            "industry": c.industry,
            "market_cap": c.market_cap,
            "pe_ratio": float(c.pe_ratio) if c.pe_ratio is not None else None,
            "dividend_yield_pct": float(c.dividend_yield_pct) if c.dividend_yield_pct is not None else None,
            "avg_volume_3m": c.avg_volume_3m,
            "week_52_high": float(c.week_52_high) if c.week_52_high is not None else None,
            "week_52_low": float(c.week_52_low) if c.week_52_low is not None else None,
            "beta_to_bet": float(c.beta_to_bet) if c.beta_to_bet is not None else None,
        }
        for c in page_rows
    ]

    return {"total": total, "offset": offset, "limit": limit, "items": items}
