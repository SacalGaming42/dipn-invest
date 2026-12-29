"""Add dividend_announcements table with seed data for top 15 BVB tickers — closes #267

Revision ID: 0021
Revises: 0020
Create Date: 2026-05-18
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: Union[str, None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dividend_announcements",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(20), nullable=False, index=True),
        sa.Column("ex_dividend_date", sa.Date, nullable=False),
        sa.Column("payment_date", sa.Date, nullable=True),
        sa.Column("amount_per_share", sa.Float, nullable=False),
        sa.Column("announced_at", sa.DateTime, nullable=True),
        sa.Column("currency", sa.String(5), nullable=False, server_default="RON"),
    )

    op.execute("""
        INSERT INTO dividend_announcements
            (ticker, ex_dividend_date, payment_date, amount_per_share, announced_at, currency)
        VALUES
            ('TLV',  '2026-05-26', '2026-06-10', 0.14,  '2026-04-15 10:00:00', 'RON'),
            ('SNP',  '2026-06-02', '2026-06-17', 0.025, '2026-04-20 10:00:00', 'RON'),
            ('SNG',  '2026-05-30', '2026-06-13', 1.50,  '2026-04-22 10:00:00', 'RON'),
            ('BRD',  '2026-06-08', '2026-06-23', 0.90,  '2026-04-25 10:00:00', 'RON'),
            ('EL',   '2026-06-16', '2026-07-01', 0.55,  '2026-05-02 10:00:00', 'RON'),
            ('FP',   '2026-06-23', '2026-07-08', 0.30,  '2026-05-05 10:00:00', 'RON'),
            ('TEL',  '2026-07-07', '2026-07-22', 2.10,  '2026-05-10 10:00:00', 'RON'),
            ('TGN',  '2026-07-13', '2026-07-28', 8.50,  '2026-05-12 10:00:00', 'RON'),
            ('COTE', '2026-07-20', '2026-08-04', 12.00, '2026-05-14 10:00:00', 'RON'),
            ('H2O',  '2026-07-27', '2026-08-11', 0.40,  '2026-05-15 10:00:00', 'RON'),
            ('WINE', '2026-08-03', '2026-08-18', 0.35,  '2026-05-16 10:00:00', 'RON'),
            ('TRP',  '2026-08-10', '2026-08-25', 0.05,  '2026-05-16 10:00:00', 'RON'),
            ('AROBS','2026-08-17', '2026-09-01', 0.04,  '2026-05-17 10:00:00', 'RON'),
            ('DIGI', '2026-09-01', '2026-09-16', 0.00,  '2026-05-17 10:00:00', 'RON'),
            ('M',    '2026-09-15', '2026-09-30', 0.10,  '2026-05-17 10:00:00', 'RON')
    """)


def downgrade() -> None:
    op.drop_table("dividend_announcements")
