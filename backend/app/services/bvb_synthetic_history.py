"""Back-fills synthetic historical OHLC for every ticker that has only the
snapshot day in `daily_quotes`.

Uses a random walk seeded from the symbol so each ticker's history is stable
across re-runs (we don't want the chart to redraw differently every time
the seed script runs). Volatility is calibrated from the snapshot day's
high/low range so a sleepy small-cap doesn't end up with TLV-sized swings.

This is *plausible-looking* data, not real history. Marked `source='synthetic'`
in the DB so we can swap it for real data later by re-running the import.
"""
from __future__ import annotations

import hashlib
import logging
import math
import random
from dataclasses import dataclass
from datetime import date as DateType, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker

logger = logging.getLogger(__name__)

# Roughly 1 trading year. 5 trading days/week × 50 weeks.
_DEFAULT_TRADING_DAYS = 252

# Hard caps on calibrated volatility — a single-trade day with high==low
# would otherwise yield σ=0 (flat line) and a stuck=20% range day would
# explode into nonsense. Conservative bounds for retail equity.
_MIN_DAILY_VOL = 0.005  # 0.5% daily stdev
_MAX_DAILY_VOL = 0.05  # 5% daily stdev


@dataclass
class SyntheticResult:
    tickers_filled: int
    tickers_skipped: int
    quotes_inserted: int


def _seed_for(symbol: str) -> int:
    """Stable per-symbol seed so re-running doesn't reshuffle the chart."""
    h = hashlib.sha256(symbol.encode()).digest()
    return int.from_bytes(h[:4], "big")


def _calibrated_vol(open_p: Decimal, high_p: Decimal, low_p: Decimal) -> float:
    """Daily volatility proxy from the snapshot day's high/low spread."""
    if open_p == 0:
        return _MIN_DAILY_VOL
    raw = float((high_p - low_p) / open_p)
    # The spread is a peak-to-peak range, not a stdev — scale it down a bit
    # so the walk feels less extreme than the single observed day suggests.
    sigma = raw * 0.5
    return max(_MIN_DAILY_VOL, min(_MAX_DAILY_VOL, sigma))


def _prev_trading_day(d: DateType) -> DateType:
    """Walk back one calendar day, skipping Sat/Sun."""
    d = d - timedelta(days=1)
    while d.weekday() >= 5:
        d = d - timedelta(days=1)
    return d


def _round4(value: float) -> Decimal:
    return Decimal(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _generate_walk(
    symbol: str,
    snapshot_date: DateType,
    snapshot_close: Decimal,
    snapshot_open: Decimal,
    snapshot_high: Decimal,
    snapshot_low: Decimal,
    snapshot_volume: int,
    days: int = _DEFAULT_TRADING_DAYS,
) -> list[dict]:
    """Generate `days` trading days of synthetic OHLC walking BACKWARD in time
    from snapshot_date - 1 trading day. The snapshot day itself is not
    overwritten (it's the real data we anchor to)."""
    rng = random.Random(_seed_for(symbol))
    sigma = _calibrated_vol(snapshot_open, snapshot_high, snapshot_low)

    # Anchor: the day after our walk = snapshot. We work backward — each
    # generated day's "close" must logically lead into the next day's "open".
    next_open = float(snapshot_open)
    avg_volume = max(snapshot_volume, 1)

    candles: list[dict] = []
    current_date = _prev_trading_day(snapshot_date)

    for _ in range(days):
        # Backward random walk: log-return ~ N(0, sigma) inverted.
        # next_open = today_close * exp(return)  =>  today_close = next_open * exp(-return)
        ret = rng.gauss(0, sigma)
        today_close = next_open * math.exp(-ret)

        # Reasonable intraday range: open within ±sigma of close, then
        # high/low extend the spread slightly.
        intraday = abs(rng.gauss(0, sigma * 0.6))
        today_open = today_close * math.exp(rng.gauss(0, sigma * 0.5))
        today_high = max(today_open, today_close) * (1 + intraday)
        today_low = min(today_open, today_close) * (1 - intraday)

        # Volume: log-normal around the snapshot volume.
        volume = int(avg_volume * math.exp(rng.gauss(0, 0.6)))
        volume = max(volume, 1)

        candles.append(
            {
                "date": current_date,
                "open": _round4(today_open),
                "high": _round4(today_high),
                "low": _round4(today_low),
                "close": _round4(today_close),
                "volume": volume,
            }
        )

        next_open = today_open  # tomorrow's open = today's open in the chain
        current_date = _prev_trading_day(current_date)

    # We built the list backward in time; reverse so it's oldest-first when
    # inserted (purely cosmetic for INSERT order — DB queries sort anyway).
    candles.reverse()
    return candles


async def backfill_history(
    db: AsyncSession,
    symbols: Iterable[str] | None = None,
    days: int = _DEFAULT_TRADING_DAYS,
) -> SyntheticResult:
    """For every ticker (or the given subset), generate synthetic history
    backward from the most recent CSV-sourced quote.

    Idempotent: a ticker that already has synthetic history is skipped
    entirely. To re-roll, delete existing `source='synthetic'` rows for
    that ticker first.
    """
    result = SyntheticResult(tickers_filled=0, tickers_skipped=0, quotes_inserted=0)

    ticker_q = select(Ticker.symbol)
    if symbols is not None:
        ticker_q = ticker_q.where(Ticker.symbol.in_(list(symbols)))
    target_symbols = (await db.execute(ticker_q)).scalars().all()

    for symbol in target_symbols:
        # Find the most recent CSV anchor for this ticker.
        anchor_row = (
            await db.execute(
                select(DailyQuote)
                .where(DailyQuote.ticker_symbol == symbol)
                .where(DailyQuote.source == "csv")
                .order_by(DailyQuote.date.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        if anchor_row is None:
            # No CSV snapshot to anchor from — nothing we can fabricate.
            result.tickers_skipped += 1
            continue

        # Skip if synthetic history already exists for this ticker. Cheap
        # existence check rather than COUNT(*).
        existing_synth = (
            await db.execute(
                select(DailyQuote.id)
                .where(DailyQuote.ticker_symbol == symbol)
                .where(DailyQuote.source == "synthetic")
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_synth is not None:
            result.tickers_skipped += 1
            continue

        candles = _generate_walk(
            symbol=symbol,
            snapshot_date=anchor_row.date,
            snapshot_close=anchor_row.close,
            snapshot_open=anchor_row.open,
            snapshot_high=anchor_row.high,
            snapshot_low=anchor_row.low,
            snapshot_volume=anchor_row.volume,
            days=days,
        )

        for c in candles:
            db.add(
                DailyQuote(
                    ticker_symbol=symbol,
                    date=c["date"],
                    open=c["open"],
                    high=c["high"],
                    low=c["low"],
                    close=c["close"],
                    volume=c["volume"],
                    source="synthetic",
                )
            )
            result.quotes_inserted += 1

        result.tickers_filled += 1

    logger.info(
        "Synthetic history backfill: filled %d tickers (+%d candles), skipped %d",
        result.tickers_filled,
        result.quotes_inserted,
        result.tickers_skipped,
    )
    return result
