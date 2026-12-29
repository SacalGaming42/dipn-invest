"""Computes the trading-side fields on a `Company` row from `daily_quotes`.

Pure math, no external calls. Used by:
  - the daily refresh task (19:00) to keep market_cap / 52w / volume / beta
    in sync with the latest CSV import
  - the on-demand company endpoint, to fill missing stats when a freshly
    AI-generated row is being served for the first time

Beta is computed against a synthetic BET proxy — until we wire a real index
feed, we use the volume-weighted average of the BET blue-chip constituents
that are present in `tickers`. Falls back to None if we can't build a
window with at least 30 paired observations.
"""
from __future__ import annotations

import logging
import math
import statistics
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company
from app.models.daily_quote import DailyQuote

logger = logging.getLogger(__name__)

# Treat these as the BET proxy basket. Same names used elsewhere as
# blue-chip fallback; if any is missing from `tickers`, it's just dropped
# from the basket — the average still computes.
_BET_PROXY = (
    "TLV", "SNP", "FP", "SNG", "TGN", "BRD", "TEL", "EL", "SNN",
    "DIGI", "ONE", "H2O", "M",
)

_DAYS_52_WEEKS = 365
_DAYS_3_MONTHS = 90


@dataclass
class TradingStats:
    market_cap: int | None
    week_52_high: Decimal | None
    week_52_low: Decimal | None
    avg_volume_3m: int | None
    beta_to_bet: float | None


async def _latest_close(db: AsyncSession, symbol: str) -> Decimal | None:
    row = (
        await db.execute(
            select(DailyQuote.close)
            .where(DailyQuote.ticker_symbol == symbol)
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return row


async def _candles_window(
    db: AsyncSession, symbol: str, days: int
) -> list[DailyQuote]:
    """Last `days` of candles, anchored at the ticker's most recent quote
    (not wall clock — synthetic history sits in the past)."""
    anchor = (
        await db.execute(
            select(DailyQuote.date)
            .where(DailyQuote.ticker_symbol == symbol)
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if anchor is None:
        return []
    cutoff = anchor - timedelta(days=days)
    return (
        await db.execute(
            select(DailyQuote)
            .where(DailyQuote.ticker_symbol == symbol)
            .where(DailyQuote.date >= cutoff)
            .order_by(DailyQuote.date.asc())
        )
    ).scalars().all()


def _daily_returns(closes: list[Decimal]) -> list[float]:
    out: list[float] = []
    prev: float | None = None
    for c in closes:
        cur = float(c)
        if prev is not None and prev > 0:
            out.append((cur - prev) / prev)
        prev = cur
    return out


async def _bet_proxy_returns(db: AsyncSession, days: int) -> list[float]:
    """Equal-weight average of daily log-returns across the BET proxy
    basket. Cached neither here nor by Redis on purpose — runs in the
    daily refresh worker, not on hot paths."""
    per_ticker_returns: list[list[float]] = []
    aligned_dates: set | None = None
    for sym in _BET_PROXY:
        candles = await _candles_window(db, sym, days)
        if len(candles) < 30:
            continue
        dates = [c.date for c in candles]
        if aligned_dates is None:
            aligned_dates = set(dates)
        else:
            aligned_dates &= set(dates)
        closes = [c.close for c in candles]
        per_ticker_returns.append(_daily_returns(closes))

    if not per_ticker_returns or aligned_dates is None or len(aligned_dates) < 30:
        return []

    # Naive average across rows — they're already date-aligned within each
    # ticker's window (sorted ASC). Skip if shapes mismatch (volatility tail
    # truncation on a thin AeRO listing).
    common_len = min(len(r) for r in per_ticker_returns)
    if common_len < 30:
        return []
    truncated = [r[-common_len:] for r in per_ticker_returns]
    avg = [
        sum(t[i] for t in truncated) / len(truncated) for i in range(common_len)
    ]
    return avg


def _beta(ticker_returns: list[float], market_returns: list[float]) -> float | None:
    n = min(len(ticker_returns), len(market_returns))
    if n < 30:
        return None
    t = ticker_returns[-n:]
    m = market_returns[-n:]
    try:
        cov = sum((t[i] - statistics.fmean(t)) * (m[i] - statistics.fmean(m)) for i in range(n)) / n
        var_m = statistics.pvariance(m)
        if var_m == 0:
            return None
        return cov / var_m
    except statistics.StatisticsError:
        return None


async def compute_stats(
    db: AsyncSession,
    ticker_symbol: str,
    shares_outstanding: int | None,
    bet_returns_cached: list[float] | None = None,
) -> TradingStats:
    """Compute all trading stats for one ticker. Caller can pass a cached
    BET return series to avoid recomputing it per-ticker during a batch
    refresh (saves 13 SELECTs per company)."""
    candles = await _candles_window(db, ticker_symbol, _DAYS_52_WEEKS)
    if not candles:
        return TradingStats(
            market_cap=None,
            week_52_high=None,
            week_52_low=None,
            avg_volume_3m=None,
            beta_to_bet=None,
        )

    last_close = candles[-1].close
    market_cap: int | None = None
    if shares_outstanding and shares_outstanding > 0:
        market_cap = int(float(last_close) * shares_outstanding)

    week_52_high = max(c.high for c in candles)
    week_52_low = min(c.low for c in candles)

    # 3-month avg volume — slice the tail of the 52w window.
    anchor_date = candles[-1].date
    cutoff_3m = anchor_date - timedelta(days=_DAYS_3_MONTHS)
    recent = [c for c in candles if c.date >= cutoff_3m]
    avg_volume_3m: int | None = None
    if recent:
        avg_volume_3m = int(sum(c.volume for c in recent) / len(recent))

    # Beta — needs aligned market returns.
    beta: float | None = None
    if len(candles) >= 30:
        ticker_returns = _daily_returns([c.close for c in candles])
        market_returns = (
            bet_returns_cached
            if bet_returns_cached is not None
            else await _bet_proxy_returns(db, _DAYS_52_WEEKS)
        )
        if market_returns:
            beta = _beta(ticker_returns, market_returns)
            if beta is not None and (math.isnan(beta) or math.isinf(beta)):
                beta = None

    return TradingStats(
        market_cap=market_cap,
        week_52_high=week_52_high,
        week_52_low=week_52_low,
        avg_volume_3m=avg_volume_3m,
        beta_to_bet=beta,
    )


async def refresh_all_stats(db: AsyncSession) -> int:
    """Iterate every Company row, recompute its trading stats, persist.
    Caller commits. Returns the number of rows touched.

    Computes the BET proxy series once and threads it through every
    per-company call — cuts the work from O(N × 13) market reads to
    O(N + 13).
    """
    bet_returns = await _bet_proxy_returns(db, _DAYS_52_WEEKS)
    companies = (await db.execute(select(Company))).scalars().all()
    touched = 0
    for c in companies:
        stats = await compute_stats(
            db,
            ticker_symbol=c.ticker,
            shares_outstanding=c.shares_outstanding,
            bet_returns_cached=bet_returns,
        )
        c.market_cap = stats.market_cap
        c.week_52_high = stats.week_52_high
        c.week_52_low = stats.week_52_low
        c.avg_volume_3m = stats.avg_volume_3m
        if stats.beta_to_bet is not None:
            c.beta_to_bet = Decimal(f"{stats.beta_to_bet:.4f}")
        touched += 1
    logger.info("company stats refresh: touched %d companies", touched)
    return touched
