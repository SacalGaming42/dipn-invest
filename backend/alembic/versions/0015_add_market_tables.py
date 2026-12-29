"""add tickers + daily_quotes for real BVB market data

Revision ID: 0015
Revises: 0014
Create Date: 2026-05-15

Replaces the mock list in `bvb_feed.py` with a DB-backed catalog of tickers
and per-day OHLC rows. Per-day uniqueness on (ticker_symbol, date) so the CSV
importer is idempotent across re-runs. The `source` column distinguishes:

  csv       — imported from a daily BVB snapshot
  synthetic — back-filled by the random-walk historical generator
  live      — written by a future live feed (not used yet)
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tickers",
        sa.Column("symbol", sa.String(16), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("market", sa.String(16), nullable=False),
        sa.Column("is_etf", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("isin", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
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
    op.create_index("ix_tickers_market", "tickers", ["market"])
    op.create_index("ix_tickers_is_active", "tickers", ["is_active"])

    op.create_table(
        "daily_quotes",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "ticker_symbol",
            sa.String(16),
            sa.ForeignKey("tickers.symbol", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("open", sa.Numeric(15, 4), nullable=False),
        sa.Column("high", sa.Numeric(15, 4), nullable=False),
        sa.Column("low", sa.Numeric(15, 4), nullable=False),
        sa.Column("close", sa.Numeric(15, 4), nullable=False),
        sa.Column("avg_price", sa.Numeric(15, 4), nullable=True),
        sa.Column("volume", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("value", sa.Numeric(20, 4), nullable=True),
        sa.Column("trades", sa.Integer, nullable=True),
        sa.Column("ref_price", sa.Numeric(15, 4), nullable=True),
        sa.Column("var_pct", sa.Numeric(8, 4), nullable=True),
        sa.Column(
            "source",
            sa.Enum("csv", "synthetic", "live", name="daily_quote_source"),
            nullable=False,
            server_default="csv",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("ticker_symbol", "date", name="uq_daily_quotes_symbol_date"),
    )
    # Hot-path query: "latest N candles for ticker X". A plain composite
    # ascending index works because the planner can scan it backward when
    # the query orders by date DESC.
    op.create_index(
        "ix_daily_quotes_symbol_date",
        "daily_quotes",
        ["ticker_symbol", "date"],
    )


def downgrade() -> None:
    op.drop_index("ix_daily_quotes_symbol_date", table_name="daily_quotes")
    op.drop_table("daily_quotes")
    # MariaDB inlines ENUM with the column — no separate type to drop here.
    op.drop_index("ix_tickers_is_active", table_name="tickers")
    op.drop_index("ix_tickers_market", table_name="tickers")
    op.drop_table("tickers")
