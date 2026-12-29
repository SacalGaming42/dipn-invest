from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    ticker: Mapped[str] = mapped_column(String(16), nullable=False)
    order_type: Mapped[str] = mapped_column(
        Enum("buy", "sell", name="order_type_enum"),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    # execution_type: "market" | "limit" | "stop_limit"
    execution_type: Mapped[str] = mapped_column(String(20), default="limit", nullable=False)
    price: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    stop_price: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)

    status: Mapped[str] = mapped_column(
        Enum("pending", "submitted", "filled", "cancelled", "rejected", name="order_status_enum"),
        default="pending",
        nullable=False,
    )
    # "fok" added to validity; MySQL prod needs:
    # ALTER TABLE orders MODIFY COLUMN validity ENUM('day','gtc','fok') NOT NULL DEFAULT 'day';
    validity: Mapped[str] = mapped_column(
        Enum("day", "gtc", "fok", name="order_validity_enum"),
        default="day",
        nullable=False,
    )

    is_paper: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    goldring_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_orders_user_idempotency"),
    )

    user = relationship("User", back_populates="orders")
