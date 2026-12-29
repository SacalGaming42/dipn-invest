"""End-of-day BVB quotes via Yahoo Finance.

The BVB intra-day scraper (`bvb_intraday_scrape.py`) gives us a fresher
"last price" snapshot during market hours, but no OHLC and no volume.
This module fills in the rest: every weekday at ~19:00 Bucharest time
(20:00 server in DST, 19:00 in winter) we pull each active ticker from
Yahoo (`{symbol}.RO`), take the most recent row from a 5-day history
window, and upsert it into `daily_quotes` with `source='live'`.

Why a 5-day window:
  - Yahoo doesn't always have *yesterday* — feeds lag by a day for some
    BVB symbols (especially Standard / Int'l). Pulling 5 days lets us
    catch up gaps without doing per-ticker date arithmetic.
  - We still only persist the most recent row per ticker per fire, but
    the upsert is keyed on `(ticker_symbol, date)` so re-running the
    job is idempotent.

Why we don't import historical years here:
  - The CSV importer (PR #15) seeds ~252 synthetic days per ticker so
    charts render on day one. This loop only keeps the *tail* fresh —
    real historical back-fill is out of scope for the demo and would
    burn Yahoo's free-tier quota.

`yfinance` is synchronous (urllib under the hood). We wrap each call
in `asyncio.to_thread` so the event loop keeps serving HTTP requests
while the EOD sweep runs.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date as DateType, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.mysql import insert as mysql_insert

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker

logger = logging.getLogger(__name__)

# Daily EOD fire — 19:00 Europe/Bucharest. The server clock is UTC; we
# pick 17:00 UTC which lands at 20:00 local in DST (summer) and 19:00
# local in winter. That's after the 17:55 close + the BVB settlement
# window, which is what we want — close-of-day data only.
_DAILY_FIRE_HOUR_UTC = 17
_DAILY_FIRE_MINUTE_UTC = 0

# When DEMO_MODE is on we skip the real Yahoo calls and just log.
# Useful for local dev where you don't want background HTTP storms.
_DEMO_SLEEP_SECONDS = 6 * 3600  # 6h


def _seconds_until_next_fire(now: datetime | None = None) -> float:
    """Time until the next 17:00 UTC tick (i.e. ~19:00 Bucharest)."""
    now = now or datetime.now(timezone.utc)
    today_fire = datetime.combine(
        now.date(),
        time(_DAILY_FIRE_HOUR_UTC, _DAILY_FIRE_MINUTE_UTC, tzinfo=timezone.utc),
    )
    if now < today_fire:
        return (today_fire - now).total_seconds()
    return ((today_fire + timedelta(days=1)) - now).total_seconds()


def _fetch_yf_history(symbol: str, period: str = "5d") -> Any:
    """Blocking yfinance call — must run via `asyncio.to_thread`.

    Returns the pandas DataFrame from `Ticker.history()`. We catch
    everything here because yfinance throws a wide variety of errors
    (rate limits, JSON decode, missing symbols) and we never want one
    bad ticker to abort the sweep.
    """
    # Import lazily so the module is import-safe even if yfinance is
    # broken / missing in some weird dev env.
    import yfinance as yf

    try:
        t = yf.Ticker(f"{symbol}.RO")
        return t.history(period=period, auto_adjust=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("yfinance fetch failed for %s: %s", symbol, exc)
        return None


async def _previous_close(db, symbol: str, before: DateType) -> Decimal | None:
    """The most recent close *strictly before* `before`. Used as the
    `ref_price` for the var_pct calculation."""
    row = (
        await db.execute(
            select(DailyQuote.close)
            .where(DailyQuote.ticker_symbol == symbol)
            .where(DailyQuote.date < before)
            .order_by(DailyQuote.date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return row


def _row_to_decimals(yf_row: Any) -> dict[str, Any] | None:
    """Coerce a yfinance row (pandas Series) into the columns our table
    expects. Returns None if the row has NaN price fields."""
    try:
        o = float(yf_row["Open"])
        h = float(yf_row["High"])
        lo = float(yf_row["Low"])
        c = float(yf_row["Close"])
        v = int(yf_row["Volume"]) if yf_row["Volume"] == yf_row["Volume"] else 0
    except (KeyError, TypeError, ValueError):
        return None

    # NaN check (NaN != NaN in IEEE-754). yfinance leaves NaNs on
    # holidays / data-missing rows; skip them rather than persist 0s.
    for n in (o, h, lo, c):
        if n != n:  # noqa: PLR0124
            return None

    return {
        "open": Decimal(f"{o:.4f}"),
        "high": Decimal(f"{h:.4f}"),
        "low": Decimal(f"{lo:.4f}"),
        "close": Decimal(f"{c:.4f}"),
        "volume": v,
    }


async def _upsert_quote(
    db, symbol: str, quote_date: DateType, values: dict[str, Any]
) -> bool:
    """Upsert a single (ticker, date) row. Returns True if anything was
    inserted or updated."""
    ref_price = await _previous_close(db, symbol, quote_date)
    close = values["close"]
    if ref_price is not None and ref_price != 0:
        var_pct = (close - ref_price) / ref_price * Decimal("100")
        # Quantize to the column's scale (Numeric(8, 4)) to avoid
        # InvalidOperation on persistence.
        var_pct = var_pct.quantize(Decimal("0.0001"))
    else:
        var_pct = Decimal("0.0000")

    payload = {
        "ticker_symbol": symbol,
        "date": quote_date,
        "open": values["open"],
        "high": values["high"],
        "low": values["low"],
        "close": close,
        "volume": values["volume"],
        "ref_price": ref_price,
        "var_pct": var_pct,
        "source": "live",
    }

    stmt = mysql_insert(DailyQuote).values(**payload)
    stmt = stmt.on_duplicate_key_update(
        open=text("VALUES(open)"),
        high=text("VALUES(high)"),
        low=text("VALUES(low)"),
        close=text("VALUES(close)"),
        volume=text("VALUES(volume)"),
        ref_price=text("VALUES(ref_price)"),
        var_pct=text("VALUES(var_pct)"),
        source=text("VALUES(source)"),
    )
    result = await db.execute(stmt)
    # MySQL rowcount is 1 for INSERT, 2 for UPDATE — both count as a touch.
    return result.rowcount in (1, 2)


async def _fetch_one(db, symbol: str) -> bool:
    """Pull yfinance history for `symbol`, persist the latest row.
    Returns True if a row was upserted."""
    df = await asyncio.to_thread(_fetch_yf_history, symbol)
    if df is None or len(df) == 0:
        # Yahoo doesn't list this symbol (off-exchange, recently
        # delisted, or BVB-only). Silent skip is correct here — the
        # CSV importer is the authoritative source for those.
        return False

    # `df.index` is a DatetimeIndex; take the last row.
    last_index = df.index[-1]
    last_row = df.iloc[-1]
    try:
        # Yahoo returns timezone-aware US/Eastern timestamps; convert
        # to naive date in BVB's calendar by stripping tz first.
        quote_date = last_index.to_pydatetime().date()
    except Exception:  # noqa: BLE001
        quote_date = datetime.now(timezone.utc).date()

    values = _row_to_decimals(last_row)
    if values is None:
        logger.debug("yfinance: %s last row has NaN price, skipping", symbol)
        return False

    return await _upsert_quote(db, symbol, quote_date, values)


async def fetch_eod_for_active_tickers() -> int:
    """For every active ticker, pull yfinance EOD and upsert into
    `daily_quotes`. Returns the count of rows inserted or updated.

    Silently skips tickers Yahoo doesn't have. Catches per-ticker
    errors so one bad symbol never aborts the sweep.
    """
    if settings.DEMO_MODE:
        logger.info("EOD: DEMO_MODE is on — skipping yfinance fetch")
        return 0

    async with AsyncSessionLocal() as db:
        symbols = (
            await db.execute(
                select(Ticker.symbol).where(Ticker.is_active.is_(True))
            )
        ).scalars().all()

        if not symbols:
            logger.warning("EOD: no active tickers in DB, nothing to fetch")
            return 0

        logger.info("EOD: fetching yfinance for %d tickers", len(symbols))
        touched = 0
        for symbol in symbols:
            try:
                if await _fetch_one(db, symbol):
                    touched += 1
                    # Commit per ticker so a failure mid-loop doesn't
                    # roll back hours of work.
                    await db.commit()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("EOD: %s failed", symbol)
                await db.rollback()

            # Yahoo's free tier is generous but not infinite — give it
            # ~0.5s between requests so we don't get rate-limited.
            await asyncio.sleep(0.5)

        logger.info("EOD: upserted %d rows", touched)
        return touched


async def run_bvb_eod_loop() -> None:
    """Long-running task. Sleeps until the next 19:00 Bucharest tick,
    runs the EOD sweep, repeats. Cancellable via lifespan task
    cancellation."""
    while True:
        try:
            if settings.DEMO_MODE:
                logger.info(
                    "bvb_eod_loop: DEMO_MODE on — sleeping %ds",
                    _DEMO_SLEEP_SECONDS,
                )
                await asyncio.sleep(_DEMO_SLEEP_SECONDS)
                continue

            delay = _seconds_until_next_fire()
            logger.info("bvb_eod_loop: sleeping %.0fs until next fire", delay)
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise

        try:
            await fetch_eod_for_active_tickers()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("bvb_eod_loop: nightly sweep blew up")
