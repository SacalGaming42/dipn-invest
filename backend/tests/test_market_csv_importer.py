"""Smoke tests for the BVB CSV importer + synthetic history generator.

Uses in-memory SQLite + `Base.metadata.create_all` to side-step the existing
migrations (some of which use MariaDB-only ALTER patterns that don't run on
SQLite). The point here is to test our two new services, not the migration
chain — alembic upgrade is exercised by the backend CI job against MariaDB.
"""
from __future__ import annotations

from datetime import date as DateType, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.models  # noqa: F401 — register all ORM classes before create_all
from app.core.database import Base
from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker
from app.services.bvb_csv_importer import import_csv
from app.services.bvb_synthetic_history import backfill_history


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    # Enforce FKs even on SQLite. Default is OFF, which previously hid a
    # cross-table ordering bug in the seed flow: MariaDB blew up in prod with
    # `1452 foreign key constraint fails` while local tests stayed green.
    # With this pragma SQLite behaves more like the real engine.
    from sqlalchemy import event

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _connection_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        # Create just the two tables we exercise. SQLite chokes on the FK
        # to `users` referenced by other models, but Ticker + DailyQuote
        # have no such cross-deps.
        await conn.run_sync(lambda c: Ticker.__table__.create(c, checkfirst=True))
        await conn.run_sync(lambda c: DailyQuote.__table__.create(c, checkfirst=True))
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()


_SNAPSHOT_DATE = DateType(2026, 5, 14)


# ── Filtering ─────────────────────────────────────────────────────────────────


async def test_imports_regs_stock(db_session):
    rows = [
        {
            "Symbol": "TLV", "Name": "BANCA TRANSILVANIA S.A.", "Market": "REGS",
            "Trades": "1373", "Volume": "343511", "Value": "13325911.18",
            "Open": "38.68", "Low": "38.50", "High": "39.08",
            "Avg.": "38.80", "Close": "38.54", "Ref. price": "38.68", "Var (%)": "-0.36",
        }
    ]
    result = await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    assert result.tickers_inserted == 1
    assert result.quotes_inserted == 1
    assert result.rows_skipped == 0

    ticker = (await db_session.execute(select(Ticker).where(Ticker.symbol == "TLV"))).scalar_one()
    assert ticker.market == "REGS"
    assert ticker.is_etf is False

    quote = (await db_session.execute(select(DailyQuote).where(DailyQuote.ticker_symbol == "TLV"))).scalar_one()
    assert quote.close == Decimal("38.54")
    assert quote.source == "csv"


async def test_imports_etf_with_etf_flag(db_session):
    rows = [
        {
            "Symbol": "BTBETRETF", "Name": "FONDUL DESCHIS DE INVESTITII BT INDEX ROMANIA ETF BET TR",
            "Market": "REGS", "Trades": "712", "Volume": "552099", "Value": "5778552.86",
            "Open": "10.42", "Low": "10.39", "High": "10.50",
            "Avg.": "10.466", "Close": "10.45", "Ref. price": "10.36", "Var (%)": "0.87",
        }
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    ticker = (await db_session.execute(select(Ticker).where(Ticker.symbol == "BTBETRETF"))).scalar_one()
    assert ticker.is_etf is True


async def test_skips_turbo_certificate(db_session):
    rows = [
        {
            "Symbol": "RBTLVTL11", "Name": "Turbo Long Certificates on Banca",
            "Market": "RGSP", "Trades": "9", "Volume": "1119", "Value": "26912.22",
            "Open": "23.84", "Low": "23.84", "High": "24.19",
            "Avg.": "24.05", "Close": "24.08", "Ref. price": "23.96", "Var (%)": "0.5",
        }
    ]
    result = await import_csv(db_session, rows, _SNAPSHOT_DATE)
    assert result.tickers_inserted == 0
    assert result.rows_skipped == 1


async def test_skips_treasury_bond(db_session):
    rows = [
        {
            "Symbol": "R2608A", "Name": "MINISTERUL FINANTELOR",
            "Market": "REGT", "Trades": "21", "Volume": "3849", "Value": "406926.87",
            "Open": "99.9506", "Low": "99.95", "High": "100.35",
            "Avg.": "100.023", "Close": "100.35", "Ref. price": "100.0", "Var (%)": "0.35",
        }
    ]
    result = await import_csv(db_session, rows, _SNAPSHOT_DATE)
    assert result.rows_skipped == 1


# ── Idempotency ───────────────────────────────────────────────────────────────


async def test_reimport_same_csv_is_idempotent(db_session):
    rows = [
        {
            "Symbol": "SNP", "Name": "OMV PETROM S.A.", "Market": "REGS",
            "Trades": "1790", "Volume": "14135960", "Value": "14526857.70",
            "Open": "1.02", "Low": "1.011", "High": "1.035",
            "Avg.": "1.028", "Close": "1.031", "Ref. price": "1.057", "Var (%)": "-2.46",
        }
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    # Second import — should update, not duplicate.
    result = await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()
    assert result.tickers_inserted == 0
    assert result.quotes_inserted == 0
    # Total quotes for SNP should still be exactly 1.
    count = (await db_session.execute(
        select(DailyQuote).where(DailyQuote.ticker_symbol == "SNP")
    )).scalars().all()
    assert len(count) == 1


# ── Synthetic history ─────────────────────────────────────────────────────────


async def test_synthetic_backfill_creates_252_days(db_session):
    rows = [
        {
            "Symbol": "TLV", "Name": "BANCA TRANSILVANIA S.A.", "Market": "REGS",
            "Trades": "1373", "Volume": "343511", "Value": "13325911.18",
            "Open": "38.68", "Low": "38.50", "High": "39.08",
            "Avg.": "38.80", "Close": "38.54", "Ref. price": "38.68", "Var (%)": "-0.36",
        }
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    result = await backfill_history(db_session, days=252)
    await db_session.commit()

    assert result.tickers_filled == 1
    assert result.quotes_inserted == 252

    all_quotes = (await db_session.execute(
        select(DailyQuote).where(DailyQuote.ticker_symbol == "TLV").order_by(DailyQuote.date)
    )).scalars().all()
    assert len(all_quotes) == 253  # 252 synthetic + 1 csv anchor


async def test_synthetic_backfill_is_idempotent(db_session):
    rows = [
        {
            "Symbol": "SNP", "Name": "OMV PETROM", "Market": "REGS",
            "Trades": "1", "Volume": "1000", "Value": "1000",
            "Open": "1.0", "Low": "1.0", "High": "1.0",
            "Avg.": "1.0", "Close": "1.0", "Ref. price": "1.0", "Var (%)": "0",
        }
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    first = await backfill_history(db_session, days=10)
    await db_session.commit()
    second = await backfill_history(db_session, days=10)
    await db_session.commit()

    assert first.quotes_inserted == 10
    assert second.tickers_skipped == 1
    assert second.quotes_inserted == 0


async def test_seed_flow_import_then_backfill_with_fk_enforcement(db_session):
    """Regression for the prod seed crash (`1452 foreign key constraint fails`).

    Reproduces the exact sequence used by `scripts/seed_market.py`:
    1. import_csv adds Ticker + DailyQuote rows (pending)
    2. caller commits — tickers become FK-visible
    3. backfill_history runs in a fresh tx and inserts synthetic quotes

    Before the fix, step 3's autoflush tried to write daily_quotes while
    the parent tickers were still pending in the same transaction, which
    MariaDB rejects.
    """
    rows = [
        {
            "Symbol": "BENTO", "Name": "2B Intelligent Soft", "Market": "XRS1",
            "Trades": "55", "Volume": "26614", "Value": "204186.04",
            "Open": "7.64", "Low": "7.56", "High": "7.74",
            "Avg.": "7.68", "Close": "7.74", "Ref. price": "7.66", "Var (%)": "1.04",
        },
        {
            "Symbol": "TLV", "Name": "BANCA TRANSILVANIA S.A.", "Market": "REGS",
            "Trades": "1373", "Volume": "343511", "Value": "13325911.18",
            "Open": "38.68", "Low": "38.50", "High": "39.08",
            "Avg.": "38.80", "Close": "38.54", "Ref. price": "38.68", "Var (%)": "-0.36",
        },
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    # The fix: commit between phases so the parent tickers are durably
    # written before the synthetic step queries / writes daily_quotes.
    await db_session.commit()

    result = await backfill_history(db_session, days=10)
    await db_session.commit()

    assert result.tickers_filled == 2
    assert result.quotes_inserted == 20


async def test_synthetic_walk_anchors_to_snapshot_open(db_session):
    """The most-recent synthetic candle's `open` should ≈ snapshot open, so
    the chart visually connects without a gap."""
    rows = [
        {
            "Symbol": "TLV", "Name": "BANCA TRANSILVANIA", "Market": "REGS",
            "Trades": "100", "Volume": "10000", "Value": "100000",
            "Open": "40.00", "Low": "39.50", "High": "40.50",
            "Avg.": "40.0", "Close": "40.00", "Ref. price": "40.00", "Var (%)": "0",
        }
    ]
    await import_csv(db_session, rows, _SNAPSHOT_DATE)
    await db_session.commit()

    await backfill_history(db_session, days=5)
    await db_session.commit()

    # The most-recent synthetic candle (date = snapshot_date - 1 trading day)
    # chains into the snapshot via shared "open" — within volatility bounds.
    last_synth = (await db_session.execute(
        select(DailyQuote)
        .where(DailyQuote.ticker_symbol == "TLV")
        .where(DailyQuote.source == "synthetic")
        .order_by(DailyQuote.date.desc())
        .limit(1)
    )).scalar_one()
    # The walk is calibrated to snapshot vol; the open should be in a sane
    # band around 40.00 (within ~30% — random walk has long tails).
    assert Decimal("28.00") <= last_synth.open <= Decimal("52.00")
