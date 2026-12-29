"""Synthesizes the BET headline index from a basket of BVB blue chips.

BVB doesn't publish the BET as a downloadable ticker — they license it.
For the demo we compute an equal-weighted average across the 13 blue chips
that already live in `tickers` (TLV, SNP, FP, SNG, TGN, BRD, TEL, EL, SNN,
DIGI, ONE, H2O, M). The shape of the resulting curve tracks the BVB blue-
chip market closely enough for educational use; the absolute level is
rescaled so the latest close lands near the public BET level
(~17,800 pts) — so the chart reads "BET" to a Romanian retail user.

Returns a payload identical in shape to `QuoteDetailResponse` so the
existing chart components can render it without a special branch.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date as DateType, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker

logger = logging.getLogger(__name__)

# BET basket. Same constituents as company_stats_computer._BET_PROXY so the
# beta-vs-BET calculation in the company profile uses the same definition.
# Order doesn't matter — we equal-weight.
_BET_BASKET = (
    "TLV", "SNP", "FP", "SNG", "TGN", "BRD", "TEL", "EL", "SNN",
    "DIGI", "ONE", "H2O", "M",
)

# Target close for the most recent candle. The landing-page ticker tape
# shows BET at 17 842,30 — picking a sticky round number near it gives the
# chart a believable scale without us claiming we have BET licensed data.
_TARGET_LATEST_CLOSE = 17800.0

# Minimum basket members that must report on a given date for that date
# to count as an index data point. Smaller than the full basket because
# some thin AeRO listings have gaps in their daily_quotes; refusing to
# emit a candle whenever ANY constituent is missing would create gaps
# everywhere.
_MIN_MEMBERS_PER_CANDLE = 8

# Range → number of trading days, mirrors bvb_feed._RANGE_DAYS.
_RANGE_DAYS = {
    "1W": 7,
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "ALL": 10_000,
    "1D": 5,  # tiny window; index is daily-anchored so we still want context
}


@dataclass
class IndexCandle:
    date: DateType
    open: float
    high: float
    low: float
    close: float
    volume: int


async def _basket_quotes(
    db: AsyncSession, days: int
) -> dict[str, dict[DateType, DailyQuote]]:
    """Pull the last `days` of quotes for every basket member. Returns a
    `{symbol: {date: quote}}` map so the caller can intersect dates
    cheaply."""
    out: dict[str, dict[DateType, DailyQuote]] = {}
    # Anchor the cutoff at the most recent quote across the whole basket,
    # not wall-clock now — synthetic history sits in the past, so cutoff =
    # today would return [] until real-time data lands.
    anchor = (
        await db.execute(
            select(DailyQuote.date)
            .where(DailyQuote.ticker_symbol.in_(_BET_BASKET))
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if anchor is None:
        return out
    cutoff = anchor - timedelta(days=days)
    rows = (
        await db.execute(
            select(DailyQuote)
            .where(DailyQuote.ticker_symbol.in_(_BET_BASKET))
            .where(DailyQuote.date >= cutoff)
        )
    ).scalars().all()
    for q in rows:
        out.setdefault(q.ticker_symbol, {})[q.date] = q
    return out


async def compute_bet_candles(
    db: AsyncSession, range_key: str = "1Y"
) -> list[IndexCandle]:
    """Build a list of synthetic BET candles for the requested range.
    Equal-weight average of OHLC across all reporting basket members per
    date, then rescaled so the latest close lands near `_TARGET_LATEST_CLOSE`.
    """
    days = _RANGE_DAYS.get(range_key, 365)
    per_ticker = await _basket_quotes(db, days)
    if not per_ticker:
        return []

    # Union of dates across all basket members; we'll filter per-date by
    # how many members actually reported on that date.
    all_dates: set[DateType] = set()
    for _sym, by_date in per_ticker.items():
        all_dates.update(by_date.keys())

    raw: list[IndexCandle] = []
    for d in sorted(all_dates):
        members = [
            per_ticker[s][d] for s in _BET_BASKET if d in per_ticker.get(s, {})
        ]
        if len(members) < _MIN_MEMBERS_PER_CANDLE:
            continue
        opens = [float(m.open) for m in members]
        highs = [float(m.high) for m in members]
        lows = [float(m.low) for m in members]
        closes = [float(m.close) for m in members]
        volumes = [int(m.volume) for m in members]
        raw.append(IndexCandle(
            date=d,
            open=sum(opens) / len(opens),
            high=sum(highs) / len(highs),
            low=sum(lows) / len(lows),
            close=sum(closes) / len(closes),
            volume=sum(volumes),
        ))

    if not raw:
        return []

    # Rescale every candle so the latest close ≈ _TARGET_LATEST_CLOSE.
    # Picking this multiplier means earlier candles get rescaled by the
    # same factor — the chart's *shape* (returns) is preserved; only the
    # vertical axis units shift to BET points.
    scale = _TARGET_LATEST_CLOSE / raw[-1].close
    return [
        IndexCandle(
            date=c.date,
            open=round(c.open * scale, 2),
            high=round(c.high * scale, 2),
            low=round(c.low * scale, 2),
            close=round(c.close * scale, 2),
            volume=c.volume,
        )
        for c in raw
    ]


async def get_bet_index_payload(
    db: AsyncSession, range_key: str = "1Y"
) -> dict[str, Any]:
    """Shape an index response that drop-in replaces a `QuoteDetailResponse`
    payload. Source is reported as `synthetic` because the data comes from
    our basket average, not a licensed feed."""
    candles = await compute_bet_candles(db, range_key)
    if not candles:
        return {
            "ticker": "BET",
            "name": "Indicele BET · BVB",
            "last_price": 0.0,
            "change_pct": 0.0,
            "volume": 0,
            "open": 0.0,
            "high": 0.0,
            "low": 0.0,
            "close": 0.0,
            "currency": "puncte",
            "market": "BVB",
            "source": "synthetic",
            "candles": [],
        }

    latest = candles[-1]
    prev_close = candles[-2].close if len(candles) >= 2 else latest.close
    change_pct = (
        ((latest.close - prev_close) / prev_close * 100.0) if prev_close else 0.0
    )
    return {
        "ticker": "BET",
        "name": "Indicele BET · BVB",
        "last_price": latest.close,
        "change_pct": round(change_pct, 2),
        "volume": latest.volume,
        "open": latest.open,
        "high": latest.high,
        "low": latest.low,
        "close": prev_close,  # QuoteResponse: prev-day reference
        "currency": "puncte",
        "market": "BVB",
        "source": "synthetic",
        "candles": [
            {
                "time": c.date.isoformat(),
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
            }
            for c in candles
        ],
    }
