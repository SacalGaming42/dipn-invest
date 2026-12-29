// Mirrors backend/app/schemas/portfolio.py exactly. Keep in sync with Dev B.

export interface PortfolioSummary {
  total_value: number
  total_cost: number
  day_change_pct: number
  all_time_pnl: number
  all_time_pnl_pct: number
  is_paper: boolean
}

export interface Holding {
  ticker: string
  quantity: number
  avg_buy_price: number
  current_price: number
  value: number
  pnl_pct: number
  is_paper: boolean
}

export interface SectorSlice {
  sector: string
  pct: number
  value_ron: number
  tickers: string[]
}

export interface TickerRiskSlice {
  ticker: string
  volatility_annual_pct: number
  beta_vs_bet: number
  weight_pct: number
  contribution_pct: number | null
}

export interface PortfolioRisk {
  holdings_count: number
  total_value: number
  volatility_annual_pct: number | null
  var_95_1d: number | null
  sharpe_ratio: number | null
  concentration_hhi: number | null
  beta: number | null
  risk_score: 'scăzut' | 'mediu' | 'ridicat' | 'necunoscut'
  top_risk_contributor: string | null
  max_drawdown_pct: number | null
  sector_breakdown: SectorSlice[]
  per_ticker_risk: TickerRiskSlice[]
}
