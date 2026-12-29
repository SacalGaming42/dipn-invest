"""Financials models — issue #274."""
from datetime import date
from sqlalchemy import Date, Enum, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_PERIOD = Enum("annual", "quarterly", name="period_type_enum")
_PERIOD_BS = Enum("annual", "quarterly", name="bs_period_type_enum")
_PERIOD_CF = Enum("annual", "quarterly", name="cf_period_type_enum")


class TickerFinancials(Base):
    __tablename__ = "ticker_financials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    period_type: Mapped[str] = mapped_column(_PERIOD, nullable=False)
    period_label: Mapped[str] = mapped_column(String(20), nullable=False)
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    ebitda: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    eps: Mapped[float | None] = mapped_column(Float, nullable=True)


class TickerBalanceSheet(Base):
    __tablename__ = "ticker_balance_sheet"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    period_type: Mapped[str] = mapped_column(_PERIOD_BS, nullable=False)
    period_label: Mapped[str] = mapped_column(String(20), nullable=False)
    total_assets: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_liabilities: Mapped[float | None] = mapped_column(Float, nullable=True)
    equity: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash: Mapped[float | None] = mapped_column(Float, nullable=True)


class TickerCashflow(Base):
    __tablename__ = "ticker_cashflow"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    period_type: Mapped[str] = mapped_column(_PERIOD_CF, nullable=False)
    period_label: Mapped[str] = mapped_column(String(20), nullable=False)
    operating_cf: Mapped[float | None] = mapped_column(Float, nullable=True)
    investing_cf: Mapped[float | None] = mapped_column(Float, nullable=True)
    financing_cf: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cf: Mapped[float | None] = mapped_column(Float, nullable=True)


class AnalystEstimate(Base):
    __tablename__ = "analyst_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    consensus: Mapped[str | None] = mapped_column(String(20), nullable=True)
    buy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hold_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sell_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[date | None] = mapped_column(Date, nullable=True)
