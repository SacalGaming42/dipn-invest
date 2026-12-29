"""DividendAnnouncement model — issue #267."""
from datetime import date, datetime
from sqlalchemy import Date, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DividendAnnouncement(Base):
    __tablename__ = "dividend_announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    ex_dividend_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount_per_share: Mapped[float] = mapped_column(Float, nullable=False)
    announced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    currency: Mapped[str] = mapped_column(String(5), nullable=False, default="RON")
