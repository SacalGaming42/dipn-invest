"""Seed market data from the bundled BVB snapshot.

Run once after migration 0015 is applied:

    python -m scripts.seed_market

Idempotent — re-running re-upserts the same ticker rows and skips synthetic
back-fill for tickers that already have history. To re-roll synthetic data,
delete the existing `source='synthetic'` rows first.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Allow running from the backend/ directory directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401 — force ORM registration so cross-refs resolve
from app.core.config import settings
from app.models.company import Company
from app.models.ticker import Ticker
from app.services.bvb_csv_importer import import_csv_path
from app.services.bvb_synthetic_history import backfill_history
from app.services.company_seed_data import BET_BLUE_CHIPS
from app.services.company_stats_computer import refresh_all_stats

_SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[1] / "content" / "market" / "snapshot_20260514.csv"
)


async def seed(db: AsyncSession) -> None:
    print(f"Importing {_SNAPSHOT_PATH.name} …")
    import_result = await import_csv_path(db, _SNAPSHOT_PATH)
    print(
        f"  tickers: +{import_result.tickers_inserted} new, "
        f"{import_result.tickers_updated} updated"
    )
    print(
        f"  quotes:  +{import_result.quotes_inserted} new, "
        f"{import_result.quotes_updated} updated"
    )
    print(f"  skipped: {import_result.rows_skipped} rows")
    # Commit the import before the synthetic step. Two reasons:
    # 1. MariaDB checks FKs eagerly inside a transaction. The synthetic
    #    generator queries `tickers` and inserts `daily_quotes` rows that
    #    reference them — if those tickers are only pending in the session
    #    autoflush, ordering of the cross-table INSERTs can violate the FK.
    # 2. Synthetic fill is ~45k rows; keeping it in a separate transaction
    #    bounds the rollback cost if anything blows up mid-walk.
    await db.commit()

    print("Generating synthetic history (~252 trading days per ticker) …")
    synth = await backfill_history(db)
    print(
        f"  filled: {synth.tickers_filled} tickers (+{synth.quotes_inserted} candles), "
        f"skipped: {synth.tickers_skipped}"
    )

    await db.commit()

    # ── Companies (curated BET seed) ────────────────────────────────────────
    print("Seeding curated company profiles for BET blue chips …")
    seeded = 0
    skipped = 0
    for entry in BET_BLUE_CHIPS:
        # Only seed companies whose ticker is actually in the catalog —
        # avoids orphan rows if a BET name dropped from the CSV.
        ticker_row = (
            await db.execute(select(Ticker).where(Ticker.symbol == entry["ticker"]))
        ).scalar_one_or_none()
        if ticker_row is None:
            skipped += 1
            continue

        existing = (
            await db.execute(select(Company).where(Company.ticker == entry["ticker"]))
        ).scalar_one_or_none()
        if existing is not None:
            # Idempotent: rerunning seed leaves curated rows untouched. To
            # re-apply, delete the row first.
            skipped += 1
            continue

        db.add(Company(description_source="manual", is_ai_generated=False, **entry))
        seeded += 1
    await db.commit()
    print(f"  curated: +{seeded} seeded, {skipped} skipped (already present or no ticker)")

    # ── Refresh computed stats once for the curated set ─────────────────────
    print("Computing trading stats (52w / avg_volume_3m / beta) …")
    touched = await refresh_all_stats(db)
    await db.commit()
    print(f"  stats: refreshed {touched} companies")

    print("Done.")


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
