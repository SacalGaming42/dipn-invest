"""Sanity tests for `company_stats_computer`.

Builds a tiny synthetic price series in SQLite (FK enforcement ON to mirror
MariaDB) and asserts that the 52w / avg-volume / market-cap reductions hit
expected numbers. Doesn't exercise Gemini — that path lives in the route
integration test once we wire one in.
"""
from __future__ import annotations

from datetime import date as DateType, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.models.company import Company
from app.models.daily_quote import DailyQuote
from app.models.ticker import Ticker
from app.services.company_stats_computer import compute_stats, refresh_all_stats


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Ticker.__table__.create(c, checkfirst=True))
        await conn.run_sync(lambda c: DailyQuote.__table__.create(c, checkfirst=True))
        await conn.run_sync(lambda c: Company.__table__.create(c, checkfirst=True))

    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()


async def _seed_quotes(db, symbol: str, *, days: int, close: float, high: float, low: float, volume: int):
    """Insert `days` of identical OHLC for a ticker so the stats reductions
    have something to chew on. Anchor at today."""
    today = DateType(2026, 5, 14)
    for i in range(days):
        d = today - timedelta(days=i)
        db.add(
            DailyQuote(
                ticker_symbol=symbol,
                date=d,
                open=Decimal(str(close)),
                high=Decimal(str(high)),
                low=Decimal(str(low)),
                close=Decimal(str(close)),
                volume=volume,
                source="synthetic",
            )
        )


async def test_compute_stats_basic(db_session):
    """52w high/low and market cap derive from the OHLC series."""
    db_session.add(Ticker(symbol="TST", name="Test SA", market="REGS", is_etf=False, is_active=True))
    await db_session.flush()

    await _seed_quotes(db_session, "TST", days=120, close=10.0, high=12.0, low=8.0, volume=5000)
    await db_session.commit()

    stats = await compute_stats(db_session, "TST", shares_outstanding=1_000_000)

    assert stats.market_cap == 10_000_000
    assert stats.week_52_high == Decimal("12.0000")
    assert stats.week_52_low == Decimal("8.0000")
    assert stats.avg_volume_3m == 5000


async def test_compute_stats_no_history(db_session):
    """Ticker with no quotes returns all-None stats — caller renders dashes."""
    db_session.add(Ticker(symbol="EMPTY", name="Empty", market="XRS1", is_etf=False, is_active=True))
    await db_session.commit()

    stats = await compute_stats(db_session, "EMPTY", shares_outstanding=100_000)

    assert stats.market_cap is None
    assert stats.week_52_high is None
    assert stats.week_52_low is None
    assert stats.avg_volume_3m is None


async def test_market_cap_skipped_when_shares_unknown(db_session):
    """Without shares_outstanding (AI didn't estimate, no curated value),
    market_cap stays None even though we have a close price."""
    db_session.add(Ticker(symbol="NOSH", name="No Shares", market="XRS1", is_etf=False, is_active=True))
    await db_session.flush()
    await _seed_quotes(db_session, "NOSH", days=30, close=5.0, high=5.5, low=4.5, volume=200)
    await db_session.commit()

    stats = await compute_stats(db_session, "NOSH", shares_outstanding=None)
    assert stats.market_cap is None
    # Other reductions still work — they don't need shares_outstanding.
    assert stats.week_52_high == Decimal("5.5000")


async def test_refresh_all_stats_persists(db_session):
    """The batch refresh walks every Company row and updates its stats."""
    db_session.add(Ticker(symbol="BAT1", name="Batch 1", market="REGS", is_etf=False, is_active=True))
    db_session.add(Ticker(symbol="BAT2", name="Batch 2", market="REGS", is_etf=False, is_active=True))
    await db_session.flush()
    await _seed_quotes(db_session, "BAT1", days=60, close=2.0, high=2.5, low=1.5, volume=1000)
    await _seed_quotes(db_session, "BAT2", days=60, close=20.0, high=22.0, low=18.0, volume=300)
    db_session.add(Company(ticker="BAT1", name="Batch 1", shares_outstanding=500_000))
    db_session.add(Company(ticker="BAT2", name="Batch 2", shares_outstanding=100_000))
    await db_session.commit()

    touched = await refresh_all_stats(db_session)
    await db_session.commit()

    assert touched == 2

    from sqlalchemy import select
    bat1 = (await db_session.execute(select(Company).where(Company.ticker == "BAT1"))).scalar_one()
    assert bat1.market_cap == 1_000_000
    assert bat1.week_52_high == Decimal("2.5000")
