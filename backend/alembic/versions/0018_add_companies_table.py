"""add companies table for IBKR-style ticker info pages

Revision ID: 0018
Revises: 0017
Create Date: 2026-05-15

Replaces the 15 hardcoded `backend/content/companies/*.json` files with a
real DB-backed catalog. New rows for AeRO listings get fabricated by the
Gemini-backed `company_info_generator` service; the curated BET blue-chip
JSONs are migrated as `description_source='manual'` and never overwritten.

Trading-data columns (52w, avg_volume_3m, beta_to_bet, market_cap) refresh
nightly from `daily_quotes`; the AI-generated columns refresh only when a
ticker is first seen or an operator explicitly re-runs the generator.

Chained at 0018 because PR #237 (Stripe billing) also took 0017 with the
same `down_revision="0016"`, creating an alembic multi-head error.
Renumbered post-merge to keep the chain linear.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "companies",
        # Primary key matches `tickers.symbol` 1:1 — same identifier surface
        # area, FK with ON DELETE CASCADE so dropping a delisted ticker
        # automatically cleans up the company row too.
        sa.Column(
            "ticker",
            sa.String(16),
            sa.ForeignKey("tickers.symbol", ondelete="CASCADE"),
            primary_key=True,
        ),
        # ── Identity / narrative (AI- or operator-sourced) ──────────────────
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("sector", sa.String(64), nullable=True),
        sa.Column("industry", sa.String(128), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("founded_year", sa.Integer, nullable=True),
        sa.Column("headquarters", sa.String(128), nullable=True),
        sa.Column("employees", sa.Integer, nullable=True),
        sa.Column("ceo_name", sa.String(128), nullable=True),
        sa.Column("website", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(64), nullable=True),
        sa.Column("isin", sa.String(20), nullable=True),
        sa.Column("fiscal_year_end", sa.String(16), nullable=True),  # e.g. "31 December"
        sa.Column("bvb_profile_url", sa.String(255), nullable=True),
        # ── Fundamentals (AI estimate for AeRO; curated for BET) ────────────
        sa.Column("shares_outstanding", sa.BigInteger, nullable=True),
        sa.Column("pe_ratio", sa.Numeric(10, 2), nullable=True),
        sa.Column("eps_ttm", sa.Numeric(10, 4), nullable=True),
        sa.Column("dividend_yield_pct", sa.Numeric(6, 3), nullable=True),
        sa.Column("revenue_ttm", sa.BigInteger, nullable=True),  # RON
        sa.Column("net_income_ttm", sa.BigInteger, nullable=True),  # RON
        # ── Trading stats (computed nightly from daily_quotes) ──────────────
        sa.Column("market_cap", sa.BigInteger, nullable=True),  # last_close * shares_outstanding
        sa.Column("week_52_high", sa.Numeric(15, 4), nullable=True),
        sa.Column("week_52_low", sa.Numeric(15, 4), nullable=True),
        sa.Column("avg_volume_3m", sa.BigInteger, nullable=True),
        sa.Column("beta_to_bet", sa.Numeric(8, 4), nullable=True),
        # ── Provenance ──────────────────────────────────────────────────────
        # Distinguishes operator-curated rows from AI hallucinations. Refresh
        # job only re-asks Gemini for `gemini` and unset descriptions; it
        # never overwrites `manual` rows so curated data is durable.
        sa.Column(
            "description_source",
            sa.Enum("manual", "gemini", "bvb_scrape", name="company_description_source"),
            nullable=False,
            server_default="manual",
        ),
        sa.Column(
            "is_ai_generated",
            sa.Boolean,
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_companies_sector", "companies", ["sector"])
    op.create_index(
        "ix_companies_description_source", "companies", ["description_source"]
    )


def downgrade() -> None:
    op.drop_index("ix_companies_description_source", table_name="companies")
    op.drop_index("ix_companies_sector", table_name="companies")
    op.drop_table("companies")
