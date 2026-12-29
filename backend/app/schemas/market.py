"""Pydantic schemas for market data endpoints — issue #10."""
from typing import Literal

from pydantic import BaseModel, Field


class CompanyResponse(BaseModel):
    ticker: str
    name: str

    # Identity / narrative — all nullable so an AI-fallback row with stats-
    # only can still serialize without 500s when Gemini was unreachable.
    sector: str | None = None
    industry: str | None = None
    description: str | None = None
    founded_year: int | None = None
    headquarters: str | None = None
    employees: int | None = None
    ceo_name: str | None = None
    website: str | None = None
    phone: str | None = None
    isin: str | None = None
    fiscal_year_end: str | None = None
    bvb_profile_url: str | None = None

    # Fundamentals (curated for BET, Gemini-estimated for AeRO, unset for ETFs)
    shares_outstanding: int | None = None
    pe_ratio: float | None = None
    eps_ttm: float | None = None
    dividend_yield_pct: float | None = None
    revenue_ttm: int | None = None
    net_income_ttm: int | None = None

    # Trading stats (refreshed nightly from daily_quotes)
    market_cap: int | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    avg_volume_3m: int | None = None
    beta_to_bet: float | None = None

    # Provenance — frontend uses `is_ai_generated` to show a small "AI-
    # generated profile" badge. `description_source` lets QA filter by row
    # origin without parsing the boolean.
    description_source: Literal["manual", "gemini", "bvb_scrape"] = "manual"
    is_ai_generated: bool = False
    last_refreshed_at: str | None = None  # ISO 8601


class OHLCCandle(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class QuoteResponse(BaseModel):
    ticker: str
    name: str
    last_price: float
    change_pct: float
    volume: int
    open: float
    high: float
    low: float
    close: float
    currency: str = "RON"
    market: str = "BVB"
    # `csv` and `synthetic` come from the DB-backed feed introduced in #234
    # (BVB CSV import + random-walk back-fill). `live` is the future BVB API,
    # `cached` would be a Redis serve, `mock` is the legacy fallback for
    # off-catalog tickers. Schema must mirror `frontend/src/types/market.ts`.
    source: Literal["csv", "synthetic", "live", "cached", "mock"] = "live"


class QuoteDetailResponse(QuoteResponse):
    candles: list[OHLCCandle] = Field(default_factory=list)


class QuotesResponse(BaseModel):
    items: list[QuoteResponse]
    total: int = 0

    def model_post_init(self, __context: object) -> None:
        self.total = len(self.items)


class SessionStatusResponse(BaseModel):
    state: Literal["open", "pre-market", "closed"]
    next_open: str   # ISO 8601 UTC
    next_close: str  # ISO 8601 UTC
    holiday_name: str | None = None  # set when state=closed due to a public holiday
