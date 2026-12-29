"""Imports a BVB daily snapshot CSV into the `tickers` + `daily_quotes` tables.

The official BVB export has the header:

    Symbol,Name,Market,Trades,Volume,Value,Open,Low,High,Avg.,Close,Ref. price,Var (%)

…and mixes ~250 rows of stocks, ETFs, government bonds, corporate bonds, and
turbo certificates. We keep equities + ETFs and drop the rest — derivatives
and treasury debt aren't part of the retail demo scope.

Idempotent: re-importing the same CSV for the same date is a no-op (upsert on
ticker, insert-or-update on the (symbol, date) row).
"""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import date as DateType, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker

logger = logging.getLogger(__name__)

# Markets we keep. REGS = principal regulated; XRS1 = AeRO alternative; XRSI =
# international stocks listed on BVB (BMW, Allianz, etc.). Everything else
# (RGSP turbos, *RB bonds, REGT treasury, DEALS block trades) is dropped.
_ALLOWED_MARKETS = frozenset({"REGS", "XRS1", "XRSI"})

# Name-based filters catch the few stragglers that slip past the market filter
# (e.g. an ETF listed on REGS — we want those — but also a turbo certificate
# accidentally on REGS, which we don't).
_NAME_BLOCKLIST_SUBSTRINGS = (
    "TURBO LONG",
    "TURBO SHORT",
    "OBLIGATIUNI",
    "BONDS",
    "MINISTERUL FINANTELOR",
)

# Heuristic — name patterns that mark an entry as an ETF/fund rather than a
# regular equity. Drives the `is_etf` boolean which the frontend uses to badge
# ETF rows differently.
_ETF_PATTERNS = ("FONDUL DESCHIS", "UCITS ETF", " ETF ", " ETF")


@dataclass
class ImportResult:
    snapshot_date: DateType
    tickers_inserted: int
    tickers_updated: int
    quotes_inserted: int
    quotes_updated: int
    rows_skipped: int
    skipped_examples: list[str]

    def as_dict(self) -> dict:
        return {
            "snapshot_date": self.snapshot_date.isoformat(),
            "tickers_inserted": self.tickers_inserted,
            "tickers_updated": self.tickers_updated,
            "quotes_inserted": self.quotes_inserted,
            "quotes_updated": self.quotes_updated,
            "rows_skipped": self.rows_skipped,
            # Only first 10 to keep the response small even on a 1000-row CSV.
            "skipped_examples": self.skipped_examples[:10],
        }


def _is_etf(name: str) -> bool:
    upper = name.upper()
    return any(p in upper for p in _ETF_PATTERNS)


def _is_relevant_row(market: str, name: str) -> bool:
    if market not in _ALLOWED_MARKETS:
        return False
    upper = name.upper()
    return not any(b in upper for b in _NAME_BLOCKLIST_SUBSTRINGS)


def _to_decimal(raw: str | None) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(raw)
    except (InvalidOperation, ValueError):
        return None


def _to_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _parse_date_from_filename(path: Path) -> DateType | None:
    """`snapshot_20260514.csv` -> date(2026, 5, 14). Returns None on miss."""
    stem = path.stem  # "snapshot_20260514"
    for chunk in stem.split("_"):
        if len(chunk) == 8 and chunk.isdigit():
            try:
                return datetime.strptime(chunk, "%Y%m%d").date()
            except ValueError:
                continue
    return None


async def import_csv(
    db: AsyncSession,
    rows: Iterable[dict[str, str]],
    snapshot_date: DateType,
) -> ImportResult:
    """Upsert tickers + per-day quotes from a parsed CSV. Caller controls the
    outer transaction boundary (commits after this returns).

    Implementation note — two-pass with an inner flush:
      Pass 1: upsert all Tickers, then `await db.flush()` so MariaDB sees them
              before the FK-bearing inserts arrive.
      Pass 2: upsert DailyQuotes. The earlier flush guarantees the FK target
              rows exist inside the transaction.
    A single interleaved pass relied on SQLAlchemy's autoflush ordering and
    triggered `daily_quotes_ibfk_1` violations on MariaDB; the explicit split
    is bulletproof and cheap (~163 INSERTs in the flush).
    """
    result = ImportResult(
        snapshot_date=snapshot_date,
        tickers_inserted=0,
        tickers_updated=0,
        quotes_inserted=0,
        quotes_updated=0,
        rows_skipped=0,
        skipped_examples=[],
    )

    # Pre-load existing tickers + quotes for the snapshot date in two batched
    # queries instead of one query per row. ~250 row CSV → 2 round trips.
    existing_tickers = {
        t.symbol: t for t in (await db.execute(select(Ticker))).scalars().all()
    }
    existing_quotes = {
        q.ticker_symbol: q
        for q in (
            await db.execute(select(DailyQuote).where(DailyQuote.date == snapshot_date))
        )
        .scalars()
        .all()
    }

    # Parse + filter once so both passes operate on the same row list without
    # re-running the validation. The list comprehension also drops invalid
    # rows up front instead of double-counting them later.
    valid_rows: list[tuple[str, str, str, Decimal, Decimal, Decimal, Decimal, dict[str, str]]] = []
    for row in rows:
        symbol = (row.get("Symbol") or "").strip()
        name = (row.get("Name") or "").strip()
        market = (row.get("Market") or "").strip()

        if not symbol or not name or not market:
            result.rows_skipped += 1
            continue

        if not _is_relevant_row(market, name):
            result.rows_skipped += 1
            if len(result.skipped_examples) < 10:
                result.skipped_examples.append(f"{symbol} ({market}) — {name[:50]}")
            continue

        open_p = _to_decimal(row.get("Open"))
        close_p = _to_decimal(row.get("Close"))
        high_p = _to_decimal(row.get("High"))
        low_p = _to_decimal(row.get("Low"))

        if None in (open_p, close_p, high_p, low_p):
            result.rows_skipped += 1
            logger.warning("Skipping %s — unparsable OHLC: %r", symbol, row)
            continue

        valid_rows.append((symbol, name, market, open_p, high_p, low_p, close_p, row))

    # ── Pass 1: upsert Tickers ──────────────────────────────────────────────
    for symbol, name, market, *_ohlc, _row in valid_rows:
        ticker = existing_tickers.get(symbol)
        if ticker is None:
            ticker = Ticker(
                symbol=symbol,
                name=name,
                market=market,
                is_etf=_is_etf(name),
                is_active=True,
            )
            db.add(ticker)
            # Track so duplicate symbols later in the same CSV don't try
            # to insert twice (BVB occasionally lists the same symbol on
            # both REGS and DEALS — DEALS gets filtered above, but defense
            # in depth).
            existing_tickers[symbol] = ticker
            result.tickers_inserted += 1
        else:
            if ticker.name != name or ticker.market != market:
                ticker.name = name
                ticker.market = market
                result.tickers_updated += 1

    # Persist tickers before any FK-bearing inserts hit the wire. Within a
    # single transaction this is enough for MariaDB to satisfy `daily_quotes
    # _ibfk_1`; the outer commit still happens at the caller.
    await db.flush()

    # ── Pass 2: upsert DailyQuotes ──────────────────────────────────────────
    for symbol, _n, _m, open_p, high_p, low_p, close_p, row in valid_rows:
        quote = existing_quotes.get(symbol)
        if quote is None:
            db.add(
                DailyQuote(
                    ticker_symbol=symbol,
                    date=snapshot_date,
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    avg_price=_to_decimal(row.get("Avg.")) or _to_decimal(row.get("Avg")),
                    volume=_to_int(row.get("Volume")) or 0,
                    value=_to_decimal(row.get("Value")),
                    trades=_to_int(row.get("Trades")),
                    ref_price=_to_decimal(row.get("Ref. price")),
                    var_pct=_to_decimal(row.get("Var (%)")),
                    source="csv",
                )
            )
            result.quotes_inserted += 1
        else:
            quote.open = open_p
            quote.high = high_p
            quote.low = low_p
            quote.close = close_p
            quote.avg_price = (
                _to_decimal(row.get("Avg.")) or _to_decimal(row.get("Avg"))
            )
            quote.volume = _to_int(row.get("Volume")) or 0
            quote.value = _to_decimal(row.get("Value"))
            quote.trades = _to_int(row.get("Trades"))
            quote.ref_price = _to_decimal(row.get("Ref. price"))
            quote.var_pct = _to_decimal(row.get("Var (%)"))
            quote.source = "csv"
            result.quotes_updated += 1

    logger.info(
        "BVB CSV import for %s: tickers +%d/~%d, quotes +%d/~%d, skipped %d",
        snapshot_date,
        result.tickers_inserted,
        result.tickers_updated,
        result.quotes_inserted,
        result.quotes_updated,
        result.rows_skipped,
    )
    return result


async def import_csv_path(
    db: AsyncSession,
    path: Path,
    snapshot_date: DateType | None = None,
) -> ImportResult:
    """Convenience for the seed script — reads a file from disk and parses it
    with the standard `csv.DictReader`."""
    snapshot_date = snapshot_date or _parse_date_from_filename(path)
    if snapshot_date is None:
        raise ValueError(
            f"Cannot infer snapshot date from filename {path.name!r}. "
            "Pass snapshot_date explicitly or rename the file to include YYYYMMDD."
        )
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    return await import_csv(db, rows, snapshot_date)
