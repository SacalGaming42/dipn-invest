"""Seed education_modules with BVB-specific curriculum — issue #34 / B5.

Run once after migration 0004 is applied:
    python -m scripts.seed_education

Uses upsert logic (insert-or-skip on slug) so it is safe to run multiple times.
"""
import asyncio
import sys
from pathlib import Path

# Allow running from the backend/ directory directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.core.config import settings
import app.models  # force registration of all ORM models so cross-refs resolve
from app.models.education import EducationModule

_MODULES: list[dict] = [
    # ── BASIC ───────────────────────────────────────────────────────────────
    {
        "title": "Introducere în Bursa de Valori București (BVB)",
        "slug": "intro-bvb",
        "content_type": "basic",
        "content_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx",
        "order_index": 1,
    },
    {
        "title": "Cum să citești un grafic de acțiuni",
        "slug": "citeste-grafic-actiuni",
        "content_type": "basic",
        "content_url": None,
        "order_index": 2,
    },
    {
        "title": "Ce sunt dividendele și cum funcționează?",
        "slug": "dividende-bvb",
        "content_type": "basic",
        "content_url": None,
        "order_index": 3,
    },
    {
        "title": "Tipuri de ordine bursiere: market, limit, stop",
        "slug": "tipuri-ordine-bursiere",
        "content_type": "basic",
        "content_url": None,
        "order_index": 4,
    },
    {
        "title": "Indicii BVB: BET, BET-FI, BET-NG explicați",
        "slug": "indici-bvb-bet",
        "content_type": "basic",
        "content_url": None,
        "order_index": 5,
    },
    {
        "title": "Riscuri în investiții și cum le gestionezi",
        "slug": "riscuri-investitii",
        "content_type": "basic",
        "content_url": None,
        "order_index": 6,
    },
    # ── ADVANCED (premium) ───────────────────────────────────────────────────
    {
        "title": "Analiză fundamentală: P/E, P/B și randamentul dividendului",
        "slug": "analiza-fundamentala-bvb",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 7,
    },
    {
        "title": "Analiză tehnică: RSI, MACD și medii mobile",
        "slug": "analiza-tehnica-indicatori",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 8,
    },
    {
        "title": "Diversificarea portofoliului pe sectoare BVB",
        "slug": "diversificare-portofoliu-bvb",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 9,
    },
    {
        "title": "Fiscalitate: impozitarea câștigurilor de capital în România",
        "slug": "fiscalitate-romania",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 10,
    },
    {
        "title": "Tranzacționarea cu ETF-uri listate la BVB",
        "slug": "etf-uri-bvb",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 11,
    },
    {
        "title": "Strategii de investiție pe termen lung: DCA și value investing",
        "slug": "strategii-termen-lung",
        "content_type": "advanced",
        "content_url": None,
        "order_index": 12,
    },
]


async def seed(db: AsyncSession) -> None:
    inserted = 0
    for data in _MODULES:
        existing = await db.execute(
            select(EducationModule).where(EducationModule.slug == data["slug"])
        )
        if existing.scalar_one_or_none() is not None:
            print(f"  skip  {data['slug']} (already exists)")
            continue
        db.add(EducationModule(**data))
        inserted += 1
        print(f"  add   {data['slug']}")

    await db.commit()
    print(f"\nDone — {inserted} module(s) inserted, {len(_MODULES) - inserted} skipped.")


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
