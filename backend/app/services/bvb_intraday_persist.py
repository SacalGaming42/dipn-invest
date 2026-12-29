"""Intra-day persistence: scrape BVB → write to Redis.

This module is the bridge between `bvb_intraday_scrape.py` (cold,
testable HTTP+parse) and `bvb_feed.get_quote()` (the read path used
by every dashboard/portfolio component).

Why Redis and not the DB:
  - The scraper runs every ~30 min during market hours. Persisting
    32 inserts every 30 min into MariaDB just to overwrite the same
    row is wasteful and would noise up the audit log.
  - Frontend reads are already Redis-backed at the route layer
    (`bvb_feed._CACHE_QUOTE_KEY`). A separate `bvb:intraday:*`
    namespace lets us layer the intra-day surface on top *without*
    invalidating the route cache (that one is keyed by user tier).
  - Redis TTL handles the "stale snapshot" case automatically — if
    the scrape job dies, the keys expire 2h later and the read path
    falls back to DB+EOD without us having to invent freshness checks
    everywhere.

Schedule (driven by `run_bvb_intraday_loop`):
  - Mon–Fri 09:30–18:00 Europe/Bucharest: scrape every ~30 min.
  - Outside that window: long sleep until the next open.
  - DEMO_MODE on: skip entirely (no real BVB HTTP from a laptop dev
    instance).
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import redis.asyncio as aioredis

from app.core.config import settings
from app.services.bvb_intraday_scrape import scrape_bvb_market

logger = logging.getLogger(__name__)

# Redis namespace
_KEY_PREFIX = "bvb:intraday:"
_LAST_RUN_KEY = "bvb:scrape:last_run"
_TTL_SECONDS = 7200  # 2 hours — survives one missed scrape cycle

# Trading window (loose — BVB main session is 09:45–17:55 but the
# auction surfaces start at 09:30 and we want the snapshot ready by
# market open).
_BUCHAREST = ZoneInfo("Europe/Bucharest")
_WINDOW_OPEN = time(9, 30)
_WINDOW_CLOSE = time(18, 0)
_SCRAPE_INTERVAL_SECONDS = 1800  # 30 minutes


def _now_local() -> datetime:
    return datetime.now(_BUCHAREST)


def _is_within_trading_window(now: datetime | None = None) -> bool:
    now = now or _now_local()
    if now.weekday() >= 5:  # Saturday / Sunday
        return False
    t = now.time().replace(tzinfo=None)
    return _WINDOW_OPEN <= t < _WINDOW_CLOSE


def _seconds_until_next_window(now: datetime | None = None) -> float:
    """How long until the next 09:30 Bucharest open. Used by the loop
    when the current call lands outside trading hours."""
    now = now or _now_local()
    today_open = datetime.combine(now.date(), _WINDOW_OPEN, tzinfo=_BUCHAREST)

    # If today is a weekday and we're pre-open, fire at today's open.
    if now.weekday() < 5 and now < today_open:
        return (today_open - now).total_seconds()

    # Otherwise: walk forward day-by-day to the next weekday open.
    d = (now + timedelta(days=1)).date()
    while True:
        candidate = datetime.combine(d, _WINDOW_OPEN, tzinfo=_BUCHAREST)
        if candidate.weekday() < 5:
            return (candidate - now).total_seconds()
        d += timedelta(days=1)


async def refresh_intraday_snapshot(redis: aioredis.Redis) -> int:
    """Scrape BVB's public shares table and write one Redis key per
    quote. Returns the number of quotes persisted.

    Robust by design: if the scrape returns `[]` (network blip, BVB
    page change), we leave the existing Redis snapshot alone — TTLs
    will eventually expire and the read path falls back to DB. We do
    *not* clear the prefix on an empty fetch."""
    quotes = await scrape_bvb_market()
    if not quotes:
        # Scraper already logged. Don't touch last_run — stale data is
        # better than no data here.
        return 0

    written = 0
    pipe = redis.pipeline()
    for q in quotes:
        if q.last_price <= 0:
            continue
        payload = {
            "last_price": q.last_price,
            "change_pct": q.change_pct,
            "last_traded_at": (
                q.last_traded_at.isoformat() if q.last_traded_at else None
            ),
            "source": "bvb_scrape",
        }
        pipe.set(
            f"{_KEY_PREFIX}{q.ticker}",
            json.dumps(payload),
            ex=_TTL_SECONDS,
        )
        written += 1

    pipe.set(_LAST_RUN_KEY, datetime.now(timezone.utc).isoformat())
    await pipe.execute()

    logger.info("intraday persist: wrote %d Redis keys", written)
    return written


async def run_bvb_intraday_loop() -> None:
    """Long-running task. Wakes every 30 min during BVB trading
    hours and sleeps until next open otherwise. Cancellable."""
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        while True:
            try:
                if settings.DEMO_MODE:
                    logger.info(
                        "bvb_intraday_loop: DEMO_MODE on — sleeping 1h"
                    )
                    await asyncio.sleep(3600)
                    continue

                if not _is_within_trading_window():
                    delay = _seconds_until_next_window()
                    logger.info(
                        "bvb_intraday_loop: outside window — sleeping %.0fs",
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
            except asyncio.CancelledError:
                raise

            try:
                await refresh_intraday_snapshot(redis)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("bvb_intraday_loop: scrape iteration failed")

            try:
                await asyncio.sleep(_SCRAPE_INTERVAL_SECONDS)
            except asyncio.CancelledError:
                raise
    finally:
        try:
            await redis.aclose()
        except Exception:
            # aclose is best-effort on shutdown
            logger.debug("bvb_intraday_loop: redis aclose failed", exc_info=True)
