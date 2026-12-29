"""BVB market data feed service.

Data source: the `tickers` + `daily_quotes` tables, populated by the BVB CSV
importer (PR #15 — `app/services/bvb_csv_importer.py`). One row per ticker per
trading day; synthetic history back-fills ~1 trading year so charts can render
on day one even from a single CSV upload.

Read path:
  - `get_quote(symbol, db)`         → latest daily quote + intra-day OHLC
  - `get_ohlc(symbol, range_, db)`  → candle list for a time range
  - `list_tickers(db)`              → all active tickers (used by `/market/tickers`)

Caching is handled by Redis at the route level (15 min TTL for free tier,
bypass for premium). This module stays a thin DB adapter so the cache key
math doesn't leak into `app/api/market.py`.

`_mock_quote` / `_mock_ohlc` remain as last-resort fallbacks for the case
where the DB has no row yet (first deploy before any CSV import). They get
called only when an explicit lookup misses.
"""
from __future__ import annotations

import json
import logging
import random
from datetime import date as DateType, datetime, timedelta, timezone
from typing import Any

import redis.asyncio as aioredis
from contextlib import asynccontextmanager
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker

logger = logging.getLogger(__name__)

_DELAYED_TTL = 900  # 15 minutes — free tier cache window
_CACHE_QUOTE_KEY = "bvb:quote:{ticker}"
_CACHE_OHLC_KEY = "bvb:ohlc:{ticker}:{range}"
_OHLC_TTL = 300  # 5 min for OHLC (less volatile, but daily refresh wins)

# Intra-day Redis snapshot written by `bvb_intraday_persist.refresh_intraday_snapshot`.
# Cache TTL is 2h on the writer side; we additionally guard against
# stale-but-not-expired data here so a paused worker doesn't bleed
# yesterday's price into today's quote.
_INTRADAY_KEY = "bvb:intraday:{ticker}"
_INTRADAY_MAX_AGE_SECONDS = 7200  # 2 hours

# Range -> number of trading days to return. ALL = practical cap; with ~252
# synthetic days per ticker it covers everything we have.
_RANGE_DAYS = {
    "1W": 7,
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "ALL": 10_000,
    # Legacy values kept so old frontends that still send these don't break.
    "1D": 1,
}


@asynccontextmanager
async def _session_for(db: AsyncSession | None):
    """Yield the caller-provided session, or open a short-lived one. The
    short-lived path lets background tasks + tool-calling helpers read from
    the DB without threading `db` through their entire stack."""
    if db is not None:
        yield db
        return
    async with AsyncSessionLocal() as owned:
        yield owned


def _row_to_quote(ticker: Ticker, latest: DailyQuote) -> dict[str, Any]:
    """Shape returned to the frontend — matches the existing
    `QuoteResponse`/`QuoteDetailResponse` schemas in `app/schemas/market.py`."""
    ref = float(latest.ref_price) if latest.ref_price is not None else float(latest.close)
    return {
        "ticker": ticker.symbol,
        "name": ticker.name,
        "last_price": float(latest.close),
        "change_pct": float(latest.var_pct) if latest.var_pct is not None else 0.0,
        "volume": int(latest.volume),
        "open": float(latest.open),
        "high": float(latest.high),
        "low": float(latest.low),
        "close": float(ref),  # "close" in QuoteResponse = previous-day reference
        "currency": "RON",
        "market": ticker.market,
        "source": latest.source,
    }


async def _latest_db_quote(symbol: str, db: AsyncSession) -> dict[str, Any] | None:
    """Return the most recent (ticker, daily_quote) pair, or None if the
    ticker is unknown or has no quote rows."""
    ticker = (
        await db.execute(select(Ticker).where(Ticker.symbol == symbol.upper()))
    ).scalar_one_or_none()
    if ticker is None:
        return None

    latest = (
        await db.execute(
            select(DailyQuote)
            .where(DailyQuote.ticker_symbol == ticker.symbol)
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest is None:
        return None

    return _row_to_quote(ticker, latest)


async def _ohlc_from_db(
    symbol: str, db: AsyncSession, days: int
) -> list[dict[str, Any]]:
    """Last `days` calendar days of candles, ordered oldest→newest."""
    # Anchor cutoff at the most recent quote we have, not "now" — synthetic
    # history sits in the past, so wall-clock cutoff would return [].
    anchor = (
        await db.execute(
            select(DailyQuote.date)
            .where(DailyQuote.ticker_symbol == symbol.upper())
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if anchor is None:
        return []

    cutoff = anchor - timedelta(days=days)
    rows = (
        await db.execute(
            select(DailyQuote)
            .where(DailyQuote.ticker_symbol == symbol.upper())
            .where(DailyQuote.date >= cutoff)
            .order_by(DailyQuote.date.asc())
        )
    ).scalars().all()

    return [
        {
            "time": r.date.isoformat(),
            "open": float(r.open),
            "high": float(r.high),
            "low": float(r.low),
            "close": float(r.close),
            "volume": int(r.volume),
        }
        for r in rows
    ]


async def _intraday_overlay(
    symbol: str, redis: aioredis.Redis
) -> dict[str, Any] | None:
    """Read the `bvb:intraday:{ticker}` snapshot written by
    `bvb_intraday_persist`. Returns None if missing, malformed, or
    older than the 2h freshness window."""
    try:
        raw = await redis.get(_INTRADAY_KEY.format(ticker=symbol))
    except Exception:
        logger.debug("intraday overlay: redis get failed", exc_info=True)
        return None
    return _parse_intraday_snapshot(raw)


def _parse_intraday_snapshot(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        snap = json.loads(raw)
    except (TypeError, ValueError):
        return None

    last_traded_at = snap.get("last_traded_at")
    if last_traded_at:
        # `last_traded_at` from the scraper is naive Bucharest local.
        # If it's older than the freshness window, treat as stale.
        try:
            ts = datetime.fromisoformat(last_traded_at)
            age = (datetime.now(timezone.utc).replace(tzinfo=None) - ts.replace(tzinfo=None)).total_seconds()
            if age > _INTRADAY_MAX_AGE_SECONDS:
                return None
        except ValueError:
            # Bad timestamp — fall through, the TTL will eventually
            # evict the key anyway.
            pass

    try:
        last_price = float(snap["last_price"])
        change_pct = float(snap.get("change_pct") or 0.0)
    except (KeyError, TypeError, ValueError):
        return None

    return {
        "last_price": last_price,
        "change_pct": change_pct,
        "source": snap.get("source", "bvb_scrape"),
    }


async def get_quote(
    ticker: str,
    user_tier: str,
    redis: aioredis.Redis,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Latest snapshot for a ticker. Cache-on-read for free tier."""
    symbol = ticker.upper()
    is_premium = user_tier == "premium"
    cache_key = _CACHE_QUOTE_KEY.format(ticker=symbol)

    if not is_premium:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)

    async with _session_for(db) as session:
        quote = await _latest_db_quote(symbol, session)

    if quote is None:
        # DB has nothing — log + fall back to mock so the UI isn't blank
        # on a fresh deploy or for an off-list ticker.
        if settings.DEMO_MODE:
            logger.warning("No DB quote for %s — returning mock", symbol)
            quote = _mock_quote(symbol)
        else:
            raise LookupError(f"No quote for {symbol}")

    # Overlay the intra-day scrape on top of the DB quote so the UI
    # shows the freshest price during trading hours. OHLC / volume
    # stay from the DB row — the scraper doesn't have them.
    overlay = await _intraday_overlay(symbol, redis)
    if overlay is not None:
        quote = {
            **quote,
            "last_price": overlay["last_price"],
            "change_pct": overlay["change_pct"],
            "source": overlay["source"],
        }

    await redis.set(cache_key, json.dumps(quote), ex=_DELAYED_TTL)
    return quote


async def _latest_db_quotes(
    symbols: list[str], db: AsyncSession
) -> dict[str, dict[str, Any]]:
    """Batched equivalent of `_latest_db_quote` — one query for all symbols."""
    if not symbols:
        return {}
    latest_dates = (
        select(
            DailyQuote.ticker_symbol,
            func.max(DailyQuote.date).label("max_date"),
        )
        .where(DailyQuote.ticker_symbol.in_(symbols))
        .group_by(DailyQuote.ticker_symbol)
        .subquery()
    )
    rows = (
        await db.execute(
            select(Ticker, DailyQuote)
            .join(DailyQuote, DailyQuote.ticker_symbol == Ticker.symbol)
            .join(
                latest_dates,
                (DailyQuote.ticker_symbol == latest_dates.c.ticker_symbol)
                & (DailyQuote.date == latest_dates.c.max_date),
            )
            .where(Ticker.symbol.in_(symbols))
        )
    ).all()
    return {ticker.symbol: _row_to_quote(ticker, latest) for ticker, latest in rows}


async def get_quotes(
    tickers: list[str],
    user_tier: str,
    redis: aioredis.Redis,
    db: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    """Batched get_quote — same per-symbol semantics, but one DB round-trip
    and MGET/pipelined Redis instead of ~2 queries + 2 Redis ops per ticker
    (this serves the full tickers list, movers and discovery)."""
    symbols = [t.upper() for t in tickers]
    if not symbols:
        return []
    is_premium = user_tier == "premium"
    results: dict[str, dict[str, Any]] = {}

    # 1. Cache hits (free tier only — premium always reads through).
    to_fetch = symbols
    if not is_premium:
        try:
            cached = await redis.mget([_CACHE_QUOTE_KEY.format(ticker=s) for s in symbols])
        except Exception:
            logger.debug("get_quotes: redis mget failed", exc_info=True)
            cached = [None] * len(symbols)
        to_fetch = []
        for symbol, raw in zip(symbols, cached):
            parsed = None
            if raw:
                try:
                    parsed = json.loads(raw)
                except (TypeError, ValueError):
                    parsed = None
            if parsed is not None:
                results[symbol] = parsed
            else:
                to_fetch.append(symbol)

    # 2. One batched DB query for the misses.
    fresh: dict[str, dict[str, Any]] = {}
    if to_fetch:
        async with _session_for(db) as session:
            fresh = await _latest_db_quotes(to_fetch, session)
        for symbol in to_fetch:
            if symbol not in fresh:
                if settings.DEMO_MODE:
                    logger.warning("No DB quote for %s — returning mock", symbol)
                    fresh[symbol] = _mock_quote(symbol)
                else:
                    logger.warning("Skipping %s: No quote for %s", symbol, symbol)

    # 3. Intraday overlay for freshly fetched symbols (one MGET).
    if fresh:
        fetched_symbols = list(fresh)
        try:
            snaps = await redis.mget([_INTRADAY_KEY.format(ticker=s) for s in fetched_symbols])
        except Exception:
            logger.debug("get_quotes: intraday mget failed", exc_info=True)
            snaps = [None] * len(fetched_symbols)
        for symbol, raw in zip(fetched_symbols, snaps):
            overlay = _parse_intraday_snapshot(raw)
            if overlay is not None:
                fresh[symbol] = {
                    **fresh[symbol],
                    "last_price": overlay["last_price"],
                    "change_pct": overlay["change_pct"],
                    "source": overlay["source"],
                }

        # 4. Write-back cache in one pipeline (same TTL as get_quote).
        try:
            async with redis.pipeline(transaction=False) as pipe:
                for symbol, quote in fresh.items():
                    pipe.set(_CACHE_QUOTE_KEY.format(ticker=symbol),
                             json.dumps(quote), ex=_DELAYED_TTL)
                await pipe.execute()
        except Exception:
            logger.debug("get_quotes: cache write-back failed", exc_info=True)

        results.update(fresh)

    return [results[s] for s in symbols if s in results]


async def get_ohlc(
    ticker: str,
    timeframe: str,
    user_tier: str,
    redis: aioredis.Redis,
    db: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    """Historic OHLC for the chart. `timeframe` ∈ {1W, 1M, 3M, 6M, 1Y, ALL}.
    Legacy `1D` is honored as "yesterday's single candle"."""
    symbol = ticker.upper()
    is_premium = user_tier == "premium"
    days = _RANGE_DAYS.get(timeframe, _RANGE_DAYS["1M"])
    cache_key = _CACHE_OHLC_KEY.format(ticker=symbol, range=timeframe)

    if not is_premium:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)

    async with _session_for(db) as session:
        candles = await _ohlc_from_db(symbol, session, days)

    if not candles and settings.DEMO_MODE:
        logger.warning("No DB OHLC for %s/%s — returning mock", symbol, timeframe)
        candles = _mock_ohlc(symbol, timeframe)

    if candles:
        await redis.set(cache_key, json.dumps(candles), ex=_OHLC_TTL)
    return candles


async def list_tickers(db: AsyncSession) -> list[str]:
    """All active ticker symbols ordered alphabetically. Falls back to a
    hardcoded blue-chip list if the table is empty (first-deploy state)."""
    rows = (
        await db.execute(
            select(Ticker.symbol).where(Ticker.is_active.is_(True)).order_by(Ticker.symbol)
        )
    ).scalars().all()
    if rows:
        return list(rows)
    return BVB_TICKERS_FALLBACK


# Legacy fallback list — only used while the DB is empty. After the first CSV
# import, `list_tickers()` returns the real catalog from `tickers`.
BVB_TICKERS_FALLBACK = [
    "TLV", "SNP", "FP", "SNG", "TGN", "BRD", "TEL", "EL", "SNN",
    "DIGI", "ONE", "TRP", "COTE", "AQ", "WINE",
]

# Kept under the old name so existing imports (e.g. `from app.services import
# bvb_feed; bvb_feed.BVB_TICKERS`) don't break — they get the fallback when
# the DB is empty, which is the only case where the hardcoded list mattered.
BVB_TICKERS = BVB_TICKERS_FALLBACK


# ---------------------------------------------------------------------------
# Mock fallback — used when the DB has nothing for a ticker (fresh deploy,
# off-list symbol). Keeps the UI from going blank during the first hour after
# Railway redeploy before someone uploads the CSV.
# ---------------------------------------------------------------------------

_MOCK_QUOTES: dict[str, dict[str, Any]] = {
    "TLV":  {"name": "Banca Transilvania",      "last_price": 25.40,  "change_pct":  1.20, "volume": 1_240_000, "open": 25.10, "high": 25.60, "low": 24.90, "close": 25.20},
    "SNP":  {"name": "OMV Petrom",              "last_price":  0.605, "change_pct": -0.49, "volume": 8_500_000, "open":  0.610, "high":  0.615, "low":  0.600, "close":  0.608},
    "FP":   {"name": "Fondul Proprietatea",     "last_price":  2.02,  "change_pct":  0.50, "volume":   980_000, "open":  2.00, "high":  2.05, "low":  1.98, "close":  2.01},
}


def _mock_quote(ticker: str) -> dict[str, Any]:
    base = _MOCK_QUOTES.get(ticker.upper(), {
        "name": ticker.upper(),
        "last_price": 10.00, "change_pct": 0.0, "volume": 100_000,
        "open": 10.00, "high": 10.10, "low": 9.90, "close": 10.00,
    })
    return {"ticker": ticker.upper(), "currency": "RON", "market": "BVB", "source": "mock", **base}


def _mock_ohlc(ticker: str, timeframe: str) -> list[dict[str, Any]]:
    """Random-walk OHLC. Stable within a UTC day so refresh doesn't flicker."""
    quote = _MOCK_QUOTES.get(ticker.upper(), {})
    base_price = quote.get("last_price", 10.0)
    base_volume = quote.get("volume", 100_000)
    now = datetime.now(timezone.utc)
    days = _RANGE_DAYS.get(timeframe, 30)
    count = min(days, 252)
    vol = 0.02

    rng = random.Random(hash((ticker.upper(), timeframe, now.date().isoformat())) & 0xFFFFFFFF)
    price = base_price * (1 + (rng.random() - 0.5) * 0.20)

    candles: list[dict[str, Any]] = []
    for i in range(count):
        t = now - timedelta(days=count - 1 - i)
        step = (rng.random() - 0.5) * 2 * vol * price
        new_price = max(price + step, 0.01)
        wick = abs(rng.gauss(0, 1)) * vol * 0.5 * price
        o = round(price, 4)
        c = round(new_price, 4)
        h = round(max(o, c) + wick, 4)
        lo = round(max(min(o, c) - wick, 0.01), 4)
        v_noise = 0.5 + rng.random() * 1.0
        volume = max(1, int(base_volume * v_noise / 5))
        candles.append({
            "time": t.date().isoformat(),
            "open": o, "high": h, "low": lo, "close": c,
            "volume": volume,
        })
        price = new_price
    return candles
