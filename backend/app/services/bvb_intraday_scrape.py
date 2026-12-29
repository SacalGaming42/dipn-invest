"""Intra-day BVB scraper — fetches the public Markets/Shares table.

The page at https://www.bvb.ro/FinancialInstruments/Markets/Shares is a
static HTML table rendered server-side: one row per traded symbol with
last price, percent change and the timestamp of the last trade.

This is the cheapest legitimate source of "fresher than EOD" data for
the BVB:
  - no API key, no auth, no licensing fee
  - same 15-minute delay BVB applies to all their free distribution
    channels (the timestamp column shows it)
  - covers all listed symbols (Premium, Standard and Int'l)

Limitations:
  - no volume, no OHLC, no order book — those need yfinance EOD or the
    licensed feed. This module is *only* for refreshing the "last
    price" surface that drives the dashboard / portfolio P&L ticker.
  - HTML structure can change. The parser is intentionally tolerant
    (skips rows it can't read) and `scrape_bvb_market()` returns
    `[]` on hard failure rather than raising — the caller logs and
    keeps the previous snapshot.

The companion EOD path (`bvb_eod_yfinance.py`, to be added next) fills
volume + OHLC nightly. Together they replace `DEMO_MODE` mock data on
the read path.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser

import httpx

logger = logging.getLogger(__name__)

_BVB_URL = "https://www.bvb.ro/FinancialInstruments/Markets/Shares"
_TIMEOUT_SECONDS = 15.0
# A realistic browser UA — BVB sometimes returns the cached CDN page to
# bot-like UAs which omits the price table. Mirroring a real Chrome
# header avoids the issue without faking anything material.
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8",
}


@dataclass(slots=True)
class ScrapedQuote:
    """One row of the public shares table.

    `last_traded_at` is in BVB local time (Europe/Bucharest) as printed
    on the page; we return it as a naive datetime and let the caller
    decide localisation. `change_pct` is already the day variation in
    percent, not a fraction.
    """

    ticker: str
    last_price: float
    change_pct: float
    last_traded_at: datetime | None


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


class _BvbTableParser(HTMLParser):
    """Pulls rows out of the shares table.

    The BVB page wraps the table in a `<table class="...">` with a
    body of `<tr><td>...</td>...</tr>`. We don't lean on the class
    because BVB changes it occasionally; instead we collect every
    `<tr>` that has at least 6 cells where cell 0 is an uppercase
    ticker (1-6 chars) and cell 3 is parseable as a float. Anything
    else is a header or a layout row and we skip it.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_td = False
        self._in_tr = False
        self._current_cells: list[str] = []
        self._current_cell_buf: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._in_tr = True
            self._current_cells = []
        elif tag == "td" and self._in_tr:
            self._in_td = True
            self._current_cell_buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "td" and self._in_td:
            self._in_td = False
            self._current_cells.append("".join(self._current_cell_buf).strip())
        elif tag == "tr" and self._in_tr:
            self._in_tr = False
            if self._current_cells:
                self.rows.append(self._current_cells)

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._current_cell_buf.append(data)


def _parse_float(s: str) -> float | None:
    """BVB prints `38.7800` and variation like `+6.84` or `-1.23`."""
    s = s.strip().replace(",", ".")
    if not s or s in {"-", "—", "N/A"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_timestamp(s: str) -> datetime | None:
    """BVB prints `19.05.2026 17:59` (DD.MM.YYYY HH:MM)."""
    s = s.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%d.%m.%Y %H:%M")
    except ValueError:
        return None


_ISIN_TAIL_RE = re.compile(r"[A-Z]{2}[A-Z0-9]{10}$")


def _extract_ticker(cell: str) -> str | None:
    """The ticker cell is rendered as `<a><b>TLV</b></a><p>ROTLVAACNOR1</p>`,
    so after text-only flattening it looks like `TLVROTLVAACNOR1`.
    ISIN trailing format is exactly 12 chars (2-letter country code +
    10 alphanumerics), so we strip that suffix and what's left is the
    ticker.
    """
    # Drop all internal whitespace + newlines so spacing variations
    # between cell text walkers don't matter.
    s = "".join(cell.split())
    if not s:
        return None
    s = _ISIN_TAIL_RE.sub("", s)
    if 1 <= len(s) <= 8 and s.isalnum() and s.isupper():
        return s
    return None


def parse_bvb_html(html: str) -> list[ScrapedQuote]:
    """Pure function — given the page body, returns the quotes it could
    extract. Caller is expected to log and decide what to do if the
    list comes back empty (likely a page-structure change)."""
    parser = _BvbTableParser()
    parser.feed(html)

    quotes: list[ScrapedQuote] = []
    # Public table column order (after HTML→text flatten):
    #   0 = "TICKER" + ISIN (concatenated by the text walker)
    #   1 = company name
    #   2 = price in RO locale (e.g. "38,7800")
    #   3 = variation % in RO locale (e.g. "+6,84" or "0,00")
    #   4 = timestamp "DD.MM.YYYY HH:MM"
    #   5 = market category (Premium / Standard / Int'l)
    for row in parser.rows:
        if len(row) < 5:
            continue
        symbol = _extract_ticker(row[0])
        if symbol is None:
            continue
        price = _parse_float(row[2])
        if price is None or price <= 0:
            continue
        change = _parse_float(row[3].replace("+", "").replace("%", "")) or 0.0
        ts = _parse_timestamp(row[4]) if len(row) > 4 else None
        quotes.append(
            ScrapedQuote(
                ticker=symbol,
                last_price=price,
                change_pct=change,
                last_traded_at=ts,
            )
        )
    return quotes


# ---------------------------------------------------------------------------
# Fetch + entrypoint
# ---------------------------------------------------------------------------


async def fetch_bvb_html(client: httpx.AsyncClient | None = None) -> str:
    """One HTTP GET, no retry logic — the worker loop owns retry cadence."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=_TIMEOUT_SECONDS, headers=_HEADERS)
    try:
        resp = await client.get(_BVB_URL)
        resp.raise_for_status()
        return resp.text
    finally:
        if owns_client and client is not None:
            await client.aclose()


async def scrape_bvb_market() -> list[ScrapedQuote]:
    """Fetch + parse in one call. Returns `[]` on failure, never raises.

    Use the dataclass list as-is for the in-memory layer; persist into
    `daily_quotes` or a separate intra-day cache from the caller —
    keeping I/O out of this module makes it trivially testable.
    """
    try:
        html = await fetch_bvb_html()
    except Exception as exc:
        logger.warning("bvb scrape: fetch failed (%s)", exc)
        return []

    try:
        quotes = parse_bvb_html(html)
    except Exception:
        logger.exception("bvb scrape: parse blew up")
        return []

    if not quotes:
        logger.warning(
            "bvb scrape: parsed 0 quotes — page structure may have changed"
        )
    else:
        logger.info(
            "bvb scrape: parsed %d quotes (latest ts=%s)",
            len(quotes),
            max((q.last_traded_at for q in quotes if q.last_traded_at), default=None),
        )
    return quotes


# ---------------------------------------------------------------------------
# CLI — `python -m app.services.bvb_intraday_scrape`
# ---------------------------------------------------------------------------


async def _main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    quotes = await scrape_bvb_market()
    print(f"\nGot {len(quotes)} quotes. Sample:")
    for q in quotes[:10]:
        ts = q.last_traded_at.isoformat() if q.last_traded_at else "—"
        print(f"  {q.ticker:6s}  {q.last_price:>10.4f} RON  {q.change_pct:+6.2f}%  ts={ts}")
    if len(quotes) > 10:
        print(f"  … {len(quotes) - 10} more")
    print(f"\nFetched at (UTC): {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    asyncio.run(_main())
