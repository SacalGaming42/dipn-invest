"""Add ticker_financials, ticker_balance_sheet, ticker_cashflow, analyst_estimates — closes #274

Revision ID: 0023
Revises: 0022
Create Date: 2026-05-18

Seed data: annual financials for last 3 years (2023–2025) for top 7 BVB tickers.
All monetary values in RON millions.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: Union[str, None] = "0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ticker_financials",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("period_type", sa.Enum("annual", "quarterly", name="period_type_enum"), nullable=False),
        sa.Column("period_label", sa.String(20), nullable=False),
        sa.Column("revenue", sa.Float, nullable=True),
        sa.Column("ebitda", sa.Float, nullable=True),
        sa.Column("net_profit", sa.Float, nullable=True),
        sa.Column("eps", sa.Float, nullable=True),
    )

    op.create_table(
        "ticker_balance_sheet",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("period_type", sa.Enum("annual", "quarterly", name="bs_period_type_enum"), nullable=False),
        sa.Column("period_label", sa.String(20), nullable=False),
        sa.Column("total_assets", sa.Float, nullable=True),
        sa.Column("total_liabilities", sa.Float, nullable=True),
        sa.Column("equity", sa.Float, nullable=True),
        sa.Column("cash", sa.Float, nullable=True),
    )

    op.create_table(
        "ticker_cashflow",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("period_type", sa.Enum("annual", "quarterly", name="cf_period_type_enum"), nullable=False),
        sa.Column("period_label", sa.String(20), nullable=False),
        sa.Column("operating_cf", sa.Float, nullable=True),
        sa.Column("investing_cf", sa.Float, nullable=True),
        sa.Column("financing_cf", sa.Float, nullable=True),
        sa.Column("free_cf", sa.Float, nullable=True),
    )

    op.create_table(
        "analyst_estimates",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(20), nullable=False, unique=True, index=True),
        sa.Column("target_price", sa.Float, nullable=True),
        sa.Column("consensus", sa.String(20), nullable=True),
        sa.Column("buy_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("hold_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("sell_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", sa.Date, nullable=True),
    )

    # ── Income statement seed (RON millions) ─────────────────────────
    op.execute("""
        INSERT INTO ticker_financials
            (ticker, period_type, period_label, revenue, ebitda, net_profit, eps)
        VALUES
            ('TLV','annual','2023',  8200,  2500, 2100, 1.80),
            ('TLV','annual','2024',  9100,  2900, 2400, 2.05),
            ('TLV','annual','2025', 10200,  3200, 2700, 2.30),
            ('SNP','annual','2023', 25000,  8500, 3800, 0.056),
            ('SNP','annual','2024', 22000,  7200, 3000, 0.044),
            ('SNP','annual','2025', 21000,  7000, 2800, 0.041),
            ('SNG','annual','2023', 10000,  6000, 3500, 5.00),
            ('SNG','annual','2024',  9000,  5500, 3200, 4.57),
            ('SNG','annual','2025',  8500,  5000, 2900, 4.14),
            ('TEL','annual','2023',  5000,   800,  300, 2.20),
            ('TEL','annual','2024',  4800,   700,  250, 1.83),
            ('TEL','annual','2025',  5200,   900,  350, 2.56),
            ('EL', 'annual','2023',  8000,   900,  350, 0.95),
            ('EL', 'annual','2024',  7500,   800,  300, 0.81),
            ('EL', 'annual','2025',  8200,  1000,  400, 1.08),
            ('BRD','annual','2023',  3500,  1400, 1000, 5.30),
            ('BRD','annual','2024',  3800,  1550, 1100, 5.83),
            ('BRD','annual','2025',  4000,  1700, 1200, 6.36),
            ('FP', 'annual','2023',  1500,  1380, 1300,0.450),
            ('FP', 'annual','2024',   900,   820,  700,0.243),
            ('FP', 'annual','2025',  1100,   980,  900,0.312)
    """)

    # ── Balance sheet seed (RON millions) ────────────────────────────
    op.execute("""
        INSERT INTO ticker_balance_sheet
            (ticker, period_type, period_label, total_assets, total_liabilities, equity, cash)
        VALUES
            ('TLV','annual','2023',135000,121000,14000, 8200),
            ('TLV','annual','2024',148000,132000,16000, 9100),
            ('TLV','annual','2025',162000,144000,18000,10200),
            ('SNP','annual','2023', 23000, 7000, 16000, 3500),
            ('SNP','annual','2024', 24500, 7800, 16700, 3200),
            ('SNP','annual','2025', 25800, 8200, 17600, 3100),
            ('SNG','annual','2023', 12000, 3500,  8500, 4200),
            ('SNG','annual','2024', 13000, 4000,  9000, 4500),
            ('SNG','annual','2025', 13800, 4200,  9600, 4800),
            ('TEL','annual','2023',  5500, 2800,  2700,  400),
            ('TEL','annual','2024',  5800, 3000,  2800,  380),
            ('TEL','annual','2025',  6200, 3100,  3100,  450),
            ('EL', 'annual','2023',  9000, 5500,  3500,  600),
            ('EL', 'annual','2024',  9500, 5800,  3700,  580),
            ('EL', 'annual','2025', 10200, 6000,  4200,  700),
            ('BRD','annual','2023', 62000,55000,  7000, 8500),
            ('BRD','annual','2024', 68000,60000,  8000, 9200),
            ('BRD','annual','2025', 74000,65000,  9000,10100),
            ('FP', 'annual','2023',  8500,  500,  8000, 1200),
            ('FP', 'annual','2024',  7800,  450,  7350, 1100),
            ('FP', 'annual','2025',  7200,  400,  6800,  950)
    """)

    # ── Cash flow seed (RON millions) ────────────────────────────────
    op.execute("""
        INSERT INTO ticker_cashflow
            (ticker, period_type, period_label, operating_cf, investing_cf, financing_cf, free_cf)
        VALUES
            ('TLV','annual','2023', 3200,-1100,-1800, 2100),
            ('TLV','annual','2024', 3600,-1200,-2100, 2400),
            ('TLV','annual','2025', 4000,-1300,-2300, 2700),
            ('SNP','annual','2023', 7500,-3200,-2000, 4300),
            ('SNP','annual','2024', 6800,-2800,-2500, 4000),
            ('SNP','annual','2025', 6500,-3000,-2200, 3500),
            ('SNG','annual','2023', 5500,-1500,-2200, 4000),
            ('SNG','annual','2024', 5000,-1400,-2100, 3600),
            ('SNG','annual','2025', 4500,-1300,-1800, 3200),
            ('TEL','annual','2023',  700, -350, -200,  350),
            ('TEL','annual','2024',  600, -300, -180,  300),
            ('TEL','annual','2025',  800, -400, -220,  400),
            ('EL', 'annual','2023',  800, -450, -250,  350),
            ('EL', 'annual','2024',  750, -400, -200,  350),
            ('EL', 'annual','2025',  900, -500, -280,  400),
            ('BRD','annual','2023', 1500, -500, -800, 1000),
            ('BRD','annual','2024', 1700, -550, -900, 1150),
            ('BRD','annual','2025', 1900, -600,-1000, 1300),
            ('FP', 'annual','2023', 1400, -100,-1100, 1300),
            ('FP', 'annual','2024',  800,  -80, -650,  720),
            ('FP', 'annual','2025',  950,  -90, -780,  860)
    """)

    # ── Analyst consensus seed ────────────────────────────────────────
    op.execute("""
        INSERT INTO analyst_estimates
            (ticker, target_price, consensus, buy_count, hold_count, sell_count, updated_at)
        VALUES
            ('TLV',  28.50, 'cumpărare',  9, 3, 1, '2026-05-01'),
            ('SNP',   0.58, 'cumpărare',  7, 4, 2, '2026-05-01'),
            ('SNG',  62.00, 'cumpărare',  8, 3, 1, '2026-05-01'),
            ('TEL',  28.00, 'neutru',     4, 6, 2, '2026-05-01'),
            ('EL',   16.50, 'neutru',     4, 5, 3, '2026-05-01'),
            ('BRD',  20.00, 'cumpărare',  7, 4, 1, '2026-05-01'),
            ('FP',    1.85, 'neutru',     5, 5, 2, '2026-05-01')
    """)


def downgrade() -> None:
    op.drop_table("analyst_estimates")
    op.drop_table("ticker_cashflow")
    op.drop_table("ticker_balance_sheet")
    op.drop_table("ticker_financials")
    # Note: ENUM types are auto-dropped by SQLAlchemy on MySQL
