"""News feed service — issue #22.

Fetches Romanian financial RSS feeds every 30 minutes, tags articles by BVB
ticker (simple keyword match on title), and persists to news_articles table.
"""
import asyncio
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

import httpx
from sqlalchemy import select, text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.news_article import NewsArticle
from app.models.ticker import Ticker
from app.services.bvb_feed import BVB_TICKERS

logger = logging.getLogger(__name__)

_FETCH_INTERVAL = 1800  # 30 minutes

# Romanian financial RSS sources. Validated 2026-05-20.
# Previous list had Profit.ro returning 404 and bursa.ro/rss/ returning HTML
# instead of XML — the news worker was silently fetching 0 articles from
# 2 of 3 sources, which looked like a stalled feed in production.
_RSS_SOURCES = [
    {"name": "Ziarul Financiar", "url": "https://www.zf.ro/rss"},
    {"name": "Bursa.ro · titluri", "url": "https://www.bursa.ro/titluri-bursa.xml"},
    {"name": "Bursa.ro · piata capital", "url": "https://www.bursa.ro/piata-capital-bursa.xml"},
    {"name": "Mediafax · economic", "url": "https://www.mediafax.ro/rss/economic.xml"},
    {"name": "Economica.net", "url": "https://www.economica.net/feed/"},
]

_LEGAL_SUFFIX_RE = re.compile(r"[\s,]+(s\.?\s?a\.?|sa)\s*$", re.IGNORECASE)


async def _build_ticker_patterns(db: AsyncSession) -> dict[str, list[re.Pattern]]:
    """Symbol + company-name patterns from the live tickers catalog.

    Symbols match case-SENSITIVELY — the old IGNORECASE version tagged the
    Romanian pronoun "el" as ticker EL (and ONE/AQ as common words). Company
    names ("Banca Transilvania" → TLV) match case-insensitively, with the
    legal suffix stripped. Falls back to the hardcoded BVB_TICKERS list only
    when the catalog table is empty (fresh deploy before the first seed).
    """
    rows = (await db.execute(select(Ticker.symbol, Ticker.name))).all()
    if not rows:
        rows = [(s, None) for s in BVB_TICKERS]
    patterns: dict[str, list[re.Pattern]] = {}
    for symbol, name in rows:
        pats = [re.compile(rf"\b{re.escape(symbol)}\b")]
        if name:
            base = _LEGAL_SUFFIX_RE.sub("", name).strip()
            if len(base) >= 4:
                pats.append(re.compile(re.escape(base), re.IGNORECASE))
        patterns[symbol] = pats
    return patterns


def _tag_ticker(text: str, patterns: dict[str, list[re.Pattern]]) -> str | None:
    for ticker, pats in patterns.items():
        if any(p.search(text) for p in pats):
            return ticker
    return None


def _tag_category(source_name: str, url: str) -> str:
    url_lower = url.lower()
    if "bvb.ro" in url_lower or "BVB" in source_name:
        return "announcement"
    if any(kw in url_lower for kw in ("corporate", "investitori", "rapoarte", "relatii-investitori")):
        return "press_release"
    return "general"


def _parse_pubdate(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw)
    except Exception:
        return None


async def _fetch_and_store(
    source_name: str,
    rss_url: str,
    ticker_patterns: dict[str, list[re.Pattern]],
) -> int:
    """Fetch one RSS feed and upsert new articles. Returns count of new rows."""
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(rss_url, headers={"User-Agent": "DIPN-Invest/1.0"})
            resp.raise_for_status()
            xml_text = resp.text
    except Exception as exc:
        logger.warning("RSS fetch failed for %s: %s", source_name, exc)
        return 0

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.warning("RSS parse error for %s: %s", source_name, exc)
        return 0

    # NB: explicit None check — Element truthiness is deprecated (an element
    # with no children is falsy, which would wrongly fall back to root).
    channel = root.find("channel")
    if channel is None:
        channel = root
    items = channel.findall("item")

    inserted = 0
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        for item in items:
            url = (item.findtext("link") or "").strip()
            title = (item.findtext("title") or "").strip()
            if not url or not title:
                continue

            summary_raw = item.findtext("description") or ""
            # Strip HTML tags from summary
            summary = re.sub(r"<[^>]+>", "", summary_raw).strip()[:2000]

            published_at = _parse_pubdate(item.findtext("pubDate"))
            ticker_tag = _tag_ticker(title + " " + summary[:200], ticker_patterns)
            category = _tag_category(source_name, url)

            ins = mysql_insert(NewsArticle).values(
                title=title[:500],
                summary=summary or None,
                source=source_name,
                url=url[:768],
                ticker_tag=ticker_tag,
                category=category,
                published_at=published_at,
                fetched_at=now,
            )
            stmt = ins.on_duplicate_key_update(
                ticker_tag=text("COALESCE(VALUES(ticker_tag), ticker_tag)"),
                fetched_at=text("VALUES(fetched_at)"),
            )
            result = await db.execute(stmt)
            if result.rowcount == 1:
                inserted += 1

        await db.commit()

    return inserted


async def fetch_all_feeds() -> None:
    total = 0
    failed: list[str] = []
    async with AsyncSessionLocal() as db:
        ticker_patterns = await _build_ticker_patterns(db)
    for src in _RSS_SOURCES:
        try:
            n = await _fetch_and_store(src["name"], src["url"], ticker_patterns)
            total += n
        except Exception as exc:
            failed.append(src["name"])
            logger.warning("RSS fetch crashed for %s: %s", src["name"], exc)
    # Always log the sweep result — silence is the symptom that hid the
    # broken URLs in the previous version. INFO when we got new rows,
    # WARNING when we hit zero across every source so it shows up at
    # default log level.
    if total > 0:
        logger.info(
            "News feed: %d new articles across %d sources (%d failed)",
            total, len(_RSS_SOURCES), len(failed),
        )
    else:
        logger.warning(
            "News feed: 0 new articles across %d sources (%d failed: %s)",
            len(_RSS_SOURCES), len(failed), ", ".join(failed) if failed else "none",
        )


async def run_news_fetcher() -> None:
    """Infinite loop — fetch RSS every 30 minutes."""
    while True:
        try:
            await fetch_all_feeds()
        except Exception as exc:
            logger.error("News fetcher error: %s", exc)
        await asyncio.sleep(_FETCH_INTERVAL)
