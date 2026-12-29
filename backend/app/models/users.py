from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)

    kyc_status: Mapped[str] = mapped_column(
        Enum("pending", "submitted", "approved", "rejected", name="kyc_status_enum"),
        default="pending",
        nullable=False,
    )
    kyc_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    kyc_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    kyc_rejection_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    kyc_auto_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    kyc_auto_review_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    kyc_auto_review_cnp_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    kyc_auto_review_face_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    kyc_auto_review_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    subscription_tier: Mapped[str] = mapped_column(
        Enum("free", "premium", name="subscription_tier_enum"),
        default="free",
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        Enum("user", "qa", "admin", name="user_role_enum"),
        default="user",
        nullable=False,
    )

    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    language: Mapped[str] = mapped_column(String(8), default="ro", nullable=False)
    dark_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pending_email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    goldring_api_key_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    goldring_api_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)

    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date(), nullable=True)
    gender: Mapped[str | None] = mapped_column(
        Enum("male", "female", "other", name="gender_enum"), nullable=True
    )
    profile_photo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    account_type: Mapped[str] = mapped_column(
        Enum("individual", "company", "agency", name="account_type_enum"),
        default="individual",
        nullable=False,
    )

    terms_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    kyc_profile = relationship("KYCProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    kyc_documents = relationship("KYCDocument", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user", cascade="all, delete-orphan")
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    portfolio_holdings = relationship("PortfolioHolding", back_populates="user", cascade="all, delete-orphan")
    watchlists = relationship("Watchlist", back_populates="user", cascade="all, delete-orphan")
    dividends = relationship("Dividend", back_populates="user", cascade="all, delete-orphan")
    subscription = relationship("Subscription", back_populates="user", uselist=False, cascade="all, delete-orphan")
    invoices = relationship("Invoice", back_populates="user", cascade="all, delete-orphan")
    price_alerts = relationship("PriceAlert", back_populates="user", cascade="all, delete-orphan")
    audit_events = relationship("AuditEvent", back_populates="user")
