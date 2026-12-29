"""Pydantic schemas for portfolio endpoints — issues #12, #15, #225."""
from pydantic import BaseModel, Field


class HoldingResponse(BaseModel):
    ticker: str
    quantity: float
    avg_buy_price: float
    current_price: float
    change_pct: float
    value: float
    pnl_pct: float
    is_paper: bool

    model_config = {"from_attributes": True}


class PortfolioSummary(BaseModel):
    total_value: float
    total_cost: float
    day_change_pct: float
    all_time_pnl: float
    all_time_pnl_pct: float
    is_paper: bool


class SectorSlice(BaseModel):
    sector: str
    pct: float
    value_ron: float
    tickers: list[str]


class TickerRiskSlice(BaseModel):
    ticker: str
    volatility_annual_pct: float
    beta_vs_bet: float
    weight_pct: float
    contribution_pct: float | None = None


class PortfolioRisk(BaseModel):
    holdings_count: int
    total_value: float
    volatility_annual_pct: float | None = None
    var_95_1d: float | None = None
    sharpe_ratio: float | None = None
    concentration_hhi: float | None = None
    beta: float | None = None
    risk_score: str
    top_risk_contributor: str | None = None
    max_drawdown_pct: float | None = None
    sector_breakdown: list[SectorSlice] = Field(default_factory=list)
    per_ticker_risk: list[TickerRiskSlice] = Field(default_factory=list)
