import { api } from './api'
import type {
  Company,
  QuoteDetail,
  QuotesList,
  SessionStatus,
  TickerRisk,
  Timeframe,
} from '../types/market'

export const marketApi = {
  listTickers: () =>
    api.get<QuotesList>('/market/tickers').then((r) => r.data),

  getTicker: (symbol: string, timeframe: Timeframe = '1D') =>
    api
      .get<QuoteDetail>(`/market/tickers/${symbol}`, { params: { timeframe } })
      .then((r) => r.data),

  getSessionStatus: () =>
    api.get<SessionStatus>('/market/session-status').then((r) => r.data),

  getRisk: (symbol: string) =>
    api.get<TickerRisk>(`/market/tickers/${symbol}/risk`).then((r) => r.data),

  getCompany: (symbol: string) =>
    api.get<Company>(`/market/companies/${symbol}`).then((r) => r.data),

  listIndices: () =>
    api.get('/market/indices').then((r) => r.data),

  // Synthetic BVB index — currently only BET. Same shape as getTicker so the
  // existing Chart + Quote components can render it as a drop-in.
  getIndex: (name: 'BET' = 'BET', timeframe: Timeframe = '1M') =>
    api
      .get<QuoteDetail>(`/market/index/${name}`, { params: { timeframe } })
      .then((r) => r.data),

  getMovers: (direction: 'up' | 'down' = 'up', limit = 5) =>
    api.get('/market/movers', { params: { direction, limit } }).then((r) => r.data),

  getIndicators: (symbol: string, timeframe: Timeframe = '1M') =>
    api.get(`/market/tickers/${symbol}/indicators`, { params: { timeframe } }).then((r) => r.data),

  getFinancials: (symbol: string, period: 'annual' | 'quarterly' = 'annual') =>
    api
      .get<FinancialsResponse>(`/market/tickers/${symbol}/financials`, { params: { period } })
      .then((r) => r.data),

  dataFreshness: () =>
    api.get<DataFreshness>('/market/data-freshness').then((r) => r.data),

  discoverByIndex: (index: string) =>
    api.get<DiscoverResponse>('/market/discover/by-index', { params: { index } }).then((r) => r.data),

  discoverBySector: (sector?: string) =>
    api
      .get<DiscoverBySectorResponse>('/market/discover/by-sector', { params: sector ? { sector } : {} })
      .then((r) => r.data),

  listSectors: () =>
    api.get<{ sectors: string[] }>('/market/discover/by-sector').then((r) => r.data),

  screen: (filters: ScreenerFilters) =>
    api.get<ScreenerResponse>('/market/screen', { params: filters }).then((r) => r.data),
}

export interface DataFreshness {
  last_updated_at: string | null
  source: 'bvb_scrape' | 'demo' | 'eod'
  delay_minutes: number | null
}

export interface FinancialRow {
  period: string
  revenue: number | null
  ebitda: number | null
  net_profit: number | null
  eps: number | null
}
export interface BalanceSheetRow {
  period: string
  total_assets: number | null
  total_liabilities: number | null
  equity: number | null
  cash: number | null
}
export interface CashFlowRow {
  period: string
  operating_cf: number | null
  investing_cf: number | null
  financing_cf: number | null
  free_cf: number | null
}
export interface AnalystEstimate {
  target_price: number | null
  consensus: string | null
  buy_count: number
  hold_count: number
  sell_count: number
  updated_at: string | null
}
export interface FinancialsResponse {
  income_statement: FinancialRow[]
  balance_sheet: BalanceSheetRow[]
  cash_flow: CashFlowRow[]
  analyst: AnalystEstimate | null
}

export interface DiscoverItem {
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
  source: string
}

export interface DiscoverResponse {
  index?: string
  sector?: string
  constituents?: number
  count?: number
  items: DiscoverItem[]
}

export interface DiscoverBySectorResponse {
  sectors?: string[]
  sector?: string
  count?: number
  items?: DiscoverItem[]
}

export interface ScreenerItem {
  ticker: string
  name: string
  sector: string | null
  industry: string | null
  market_cap: number | null
  pe_ratio: number | null
  dividend_yield_pct: number | null
  avg_volume_3m: number | null
  week_52_high: number | null
  week_52_low: number | null
  beta_to_bet: number | null
}

export interface ScreenerFilters {
  market_cap_min?: number
  market_cap_max?: number
  pe_min?: number
  pe_max?: number
  div_yield_min?: number
  div_yield_max?: number
  volume_min?: number
  sector?: string
  sort_by?: 'market_cap' | 'pe_ratio' | 'dividend_yield_pct' | 'avg_volume_3m' | 'name'
  sort_dir?: 'asc' | 'desc'
  limit?: number
  offset?: number
}

export interface ScreenerResponse {
  total: number
  offset: number
  limit: number
  items: ScreenerItem[]
}
