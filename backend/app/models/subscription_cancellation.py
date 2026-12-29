from datetime import datetime
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_REASON = Enum("price", "usability", "no-time", "missing-feature", "other", name="cancel_reason_enum")


class SubscriptionCancellation(Base):
    __tablename__ = "subscription_cancellations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason: Mapped[str] = mapped_column(_REASON, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    effective_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
