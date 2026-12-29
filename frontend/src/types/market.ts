// Mirrors backend/app/schemas/market.py.

export interface OHLCCandle {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
}

// `csv` and `synthetic` come from the DB-backed feed (PR — BVB CSV import).
// `live` is the future BVB API. `mock` is the legacy fallback for off-list
// tickers or fresh deploys before the first CSV upload.
export type QuoteSource = 'csv' | 'synthetic' | 'live' | 'cached' | 'mock'

export interface Quote {
  ticker: string
  name: string
  last_price: number
  change_pct: number
  volume: number
  open: number
  high: number
  low: number
  close: number
  currency: string
  market: string
  source: QuoteSource
}

export interface QuoteDetail extends Quote {
  candles: OHLCCandle[]
}

export interface QuotesList {
  items: Quote[]
  total: number
}

export type Timeframe = '1D' | '1W' | '1M' | '3M' | '6M' | '1Y' | 'ALL'

export type SessionState = 'open' | 'closed' | 'pre-market'

export interface SessionStatus {
  state: SessionState
  next_open: string       // ISO 8601 UTC
  next_close: string      // ISO 8601 UTC
  holiday_name: string | null
}

export type CompanyDescriptionSource = 'manual' | 'gemini' | 'bvb_scrape'

export interface Company {
  ticker: string
  name: string
  // Identity / narrative — all optional because AI-fallback rows may have
  // only stats + a name when Gemini was unreachable at first fetch.
  sector: string | null
  industry: string | null
  description: string | null
  founded_year: number | null
  headquarters: string | null
  employees: number | null
  ceo_name: string | null
  website: string | null
  phone: string | null
  isin: string | null
  fiscal_year_end: string | null
  bvb_profile_url: string | null
  // Fundamentals
  shares_outstanding: number | null
  pe_ratio: number | null
  eps_ttm: number | null
  dividend_yield_pct: number | null
  revenue_ttm: number | null
  net_income_ttm: number | null
  // Trading stats (refreshed nightly from daily_quotes)
  market_cap: number | null
  week_52_high: number | null
  week_52_low: number | null
  avg_volume_3m: number | null
  beta_to_bet: number | null
  // Provenance — show an "AI-generated profile" pill when true.
  description_source: CompanyDescriptionSource
  is_ai_generated: boolean
  last_refreshed_at: string | null
}

export type RiskScore = 'scăzut' | 'mediu' | 'ridicat' | 'necunoscut'

export interface TickerRisk {
  ticker: string
  volatility_annual_pct: number | null
  var_95_1d: number | null
  max_drawdown_pct: number | null
  beta: number | null
  risk_score: RiskScore
  candles_used: number
}
