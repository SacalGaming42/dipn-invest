import { api } from './api'
import type { Holding, PortfolioRisk, PortfolioSummary } from '../types/portfolio'

export interface UpcomingDividend {
  ticker: string
  ex_dividend_date: string
  payment_date: string | null
  amount_per_share: number
  currency: string
  quantity_held: number
  estimated_total: number
}

export interface AnnualYield {
  annual_income_ron: number
  portfolio_value_ron: number
  yield_pct: number
}

export const portfolioApi = {
  summary: (isPaper = false) =>
    api
      .get<PortfolioSummary>('/portfolio/summary', { params: { is_paper: isPaper } })
      .then((r) => r.data),

  holdings: (isPaper = false) =>
    api
      .get<Holding[]>('/portfolio/holdings', { params: { is_paper: isPaper } })
      .then((r) => r.data),

  resetPaper: () =>
    api.post<void>('/portfolio/paper/reset').then(() => undefined),

  risk: (isPaper = false) =>
    api
      .get<PortfolioRisk>('/portfolio/risk', { params: { is_paper: isPaper } })
      .then((r) => r.data),

  paperStats: () =>
    api
      .get<{
        total_trades: number
        win_rate: number | null
        avg_pct_gain: number | null
        avg_pct_loss: number | null
        portfolio_pnl_pct: number
        conversion_eligible: boolean
      }>('/portfolio/paper/stats')
      .then((r) => r.data),

  performance: (isPaper = false, range = '1M', includeBenchmark = true) =>
    api
      .get<{ portfolio: { date: string; value: number }[]; benchmark: { date: string; value: number }[] }>(
        '/portfolio/performance',
        { params: { is_paper: isPaper, range, include_benchmark: includeBenchmark } },
      )
      .then((r) => r.data),

  upcomingDividends: () =>
    api
      .get<UpcomingDividend[]>('/portfolio/dividends/upcoming')
      .then((r) => r.data),

  annualYield: () =>
    api
      .get<AnnualYield>('/portfolio/dividends/annual-yield')
      .then((r) => r.data),
}
