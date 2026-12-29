from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Company(Base):
    __tablename__ = "companies"

    ticker: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("tickers.symbol", ondelete="CASCADE"),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    founded_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    headquarters: Mapped[str | None] = mapped_column(String(128), nullable=True)
    employees: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ceo_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    isin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fiscal_year_end: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bvb_profile_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    shares_outstanding: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    pe_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    eps_ttm: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    dividend_yield_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    revenue_ttm: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    net_income_ttm: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    market_cap: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    week_52_high: Mapped[Decimal | None] = mapped_column(Numeric(15, 4), nullable=True)
    week_52_low: Mapped[Decimal | None] = mapped_column(Numeric(15, 4), nullable=True)
    avg_volume_3m: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    beta_to_bet: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)

    description_source: Mapped[str] = mapped_column(
        Enum("manual", "gemini", "bvb_scrape", name="company_description_source"),
        nullable=False,
        default="manual",
        index=True,
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
