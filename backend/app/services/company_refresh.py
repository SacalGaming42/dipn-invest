"""Background fillers for the `companies` catalog.

Three jobs live here, all driven from `app.main`'s lifespan tasks or from
admin endpoints:

  - `generate_missing_companies` — for every Ticker without a Company row,
    call Gemini and insert a row. Runs after CSV imports.
  - `refresh_stale_descriptions` — for AI-generated rows older than the
    threshold (default 14 days), regenerate description + fundamentals.
    Manual rows are never touched.
  - `daily_refresh_loop` — combined long-running task: every 24h around
    19:00 server time, refresh trading stats for all companies and fill
    missing AI rows for any new ticker.

All jobs create their own DB session via `AsyncSessionLocal` so they can run
outside an HTTP request.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.company import Company
from app.models.ticker import Ticker
from app.services import company_info_generator
from app.services.company_stats_computer import compute_stats, refresh_all_stats

logger = logging.getLogger(__name__)


# How old an AI-generated description can be before the refresh loop
# overwrites it. Two weeks is enough for the demo without burning Gemini
# quota every day.
_AI_REFRESH_AFTER_DAYS = 14

# When to fire the daily refresh. Server clock is UTC; 16:00 UTC ≈ 19:00
# Bucharest local time during DST (close enough for a demo).
_DAILY_FIRE_HOUR_UTC = 16
_DAILY_FIRE_MINUTE_UTC = 0


async def generate_for_ticker(db: AsyncSession, symbol: str) -> Company | None:
    """Generate + persist one Company row. Returns the new row, or None if
    the ticker doesn't exist in the catalog."""
    ticker_row = (
        await db.execute(select(Ticker).where(Ticker.symbol == symbol))
    ).scalar_one_or_none()
    if ticker_row is None:
        logger.warning("generate_for_ticker: %s not in catalog", symbol)
        return None

    existing = (
        await db.execute(select(Company).where(Company.ticker == symbol))
    ).scalar_one_or_none()
    if existing is not None:
        return existing  # idempotent — already populated

    info = await company_info_generator.generate(
        ticker_row.symbol,
        ticker_row.name,
        ticker_row.market,
        is_etf=ticker_row.is_etf,
    )
    is_ai = info is not None and info.description is not None

    row = Company(
        ticker=symbol,
        name=ticker_row.name,
        description_source="gemini" if is_ai else "manual",
        is_ai_generated=is_ai,
        last_refreshed_at=datetime.now(timezone.utc),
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
                setattr(row, field, v)

    # Compute trading stats inline so the row is useful even before the
    # nightly stats refresh runs.
    stats = await compute_stats(db, symbol, row.shares_outstanding)
    row.market_cap = stats.market_cap
    row.week_52_high = stats.week_52_high
    row.week_52_low = stats.week_52_low
    row.avg_volume_3m = stats.avg_volume_3m
    if stats.beta_to_bet is not None:
        from decimal import Decimal
        row.beta_to_bet = Decimal(f"{stats.beta_to_bet:.4f}")

    db.add(row)
    return row


async def generate_missing_companies(symbols: list[str] | None = None) -> int:
    """For every Ticker without a Company row (or for the given subset),
    call Gemini + persist. Designed to be queued as a BackgroundTask after
    a successful CSV import.

    Skips rate-limit / quota failures gracefully — those tickers just stay
    blank until the next refresh sweep.

    Returns the number of newly inserted Company rows.
    """
    inserted = 0
    async with AsyncSessionLocal() as db:
        # Build the candidate list inside our own session so the caller
        # doesn't have to thread one through.
        if symbols is None:
            stmt = (
                select(Ticker.symbol)
                .outerjoin(Company, Company.ticker == Ticker.symbol)
                .where(Company.ticker.is_(None))
                .where(Ticker.is_active.is_(True))
            )
            candidates = (await db.execute(stmt)).scalars().all()
        else:
            candidates = list(symbols)

        logger.info("generate_missing_companies: %d candidates", len(candidates))

        for symbol in candidates:
            try:
                row = await generate_for_ticker(db, symbol)
                if row is not None:
                    await db.commit()
                    inserted += 1
            except Exception:
                # One bad ticker shouldn't abort the rest. Roll back so the
                # session is usable for the next iteration.
                logger.exception("generate_missing_companies: %s failed", symbol)
                await db.rollback()
            # Small pause between Gemini calls — keeps us well under the
            # free-tier QPM limit (~10 RPM on gemini-2.5-flash).
            await asyncio.sleep(2.0)

    return inserted


async def refresh_stale_descriptions() -> int:
    """For AI-generated rows older than _AI_REFRESH_AFTER_DAYS, re-ask
    Gemini and update the row. Manual rows are never touched."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=_AI_REFRESH_AFTER_DAYS)
    updated = 0
    async with AsyncSessionLocal() as db:
        stmt = (
            select(Company)
            .where(Company.description_source == "gemini")
            .where(
                (Company.last_refreshed_at.is_(None))
                | (Company.last_refreshed_at < cutoff)
            )
        )
        stale = (await db.execute(stmt)).scalars().all()
        logger.info("refresh_stale_descriptions: %d stale AI rows", len(stale))

        for row in stale:
            try:
                # Re-run generation. If Gemini fails, leave row untouched —
                # better to keep yesterday's description than blank it.
                ticker_row = (
                    await db.execute(select(Ticker).where(Ticker.symbol == row.ticker))
                ).scalar_one_or_none()
                if ticker_row is None:
                    continue
                info = await company_info_generator.generate(
                    ticker_row.symbol,
                    ticker_row.name,
                    ticker_row.market,
                    is_etf=ticker_row.is_etf,
                )
                if info is None or info.description is None:
                    continue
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
                        setattr(row, field, v)
                row.last_refreshed_at = datetime.now(timezone.utc)
                row.is_ai_generated = True
                await db.commit()
                updated += 1
            except Exception:
                logger.exception("refresh_stale_descriptions: %s failed", row.ticker)
                await db.rollback()
            await asyncio.sleep(2.0)

    return updated


async def refresh_trading_stats_only() -> int:
    """Recompute the trading-side columns (market_cap, 52w, avg_volume, beta)
    for every Company. Cheap — no AI calls."""
    async with AsyncSessionLocal() as db:
        touched = await refresh_all_stats(db)
        await db.commit()
        return touched


def _seconds_until_next_fire(now: datetime | None = None) -> float:
    """How long until the next 16:00 UTC tick. Used by the daily loop to
    align fires to a fixed hour instead of drifting on uptime."""
    now = now or datetime.now(timezone.utc)
    today_fire = datetime.combine(
        now.date(), time(_DAILY_FIRE_HOUR_UTC, _DAILY_FIRE_MINUTE_UTC, tzinfo=timezone.utc)
    )
    if now < today_fire:
        return (today_fire - now).total_seconds()
    tomorrow_fire = today_fire + timedelta(days=1)
    return (tomorrow_fire - now).total_seconds()


async def daily_refresh_loop() -> None:
    """Long-running task. Sleeps until the next 19:00 Bucharest tick, runs
    the full refresh sweep, repeats. Cancellable via the lifespan task
    cancellation."""
    while True:
        try:
            delay = _seconds_until_next_fire()
            logger.info("daily_refresh_loop: sleeping %.0fs until next fire", delay)
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise

        try:
            logger.info("daily_refresh_loop: starting nightly refresh")
            touched = await refresh_trading_stats_only()
            inserted = await generate_missing_companies()
            updated = await refresh_stale_descriptions()
            logger.info(
                "daily_refresh_loop: stats=%d, new=%d, refreshed=%d",
                touched, inserted, updated,
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("daily_refresh_loop: nightly sweep blew up")
