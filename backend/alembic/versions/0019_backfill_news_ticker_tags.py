"""backfill ticker_tag for existing news_articles with NULL — closes #180

Revision ID: 0019
Revises: 0018
Create Date: 2026-05-15

Articles fetched before PR #158 improved the tagger have ticker_tag = NULL.
INSERT IGNORE never updates existing rows, so the improvement only applied to
new articles. This migration retroactively tags existing rows using the same
company-name aliases the live tagger uses.

Idempotent — only updates rows where ticker_tag IS NULL.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0019"
down_revision: Union[str, None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Each tuple: (ticker, list of LIKE patterns matched against title OR summary)
_TICKER_PATTERNS = [
    ("TLV",  ["%banca transilvania%"]),
    ("SNP",  ["%omv petrom%", "% petrom %", "%petrom\n%"]),
    ("SNG",  ["%romgaz%"]),
    ("TGN",  ["%transgaz%"]),
    ("BRD",  ["%brd%groupe%", "%brd -%", "%brd-%", "% brd %"]),
    ("TEL",  ["%transelectrica%"]),
    ("EL",   ["%electrica%"]),
    ("SNN",  ["%nuclearelectrica%"]),
    ("DIGI", ["%digi communications%", "%rcs&rds%", "%rcs rds%"]),
    ("ONE",  ["%one united%"]),
    ("TRP",  ["%teraplast%"]),
    ("COTE", ["%conpet%"]),
    ("FP",   ["%fondul proprietatea%"]),
    ("AQ",   ["%aquila part%"]),
    ("WINE", ["%purcari%"]),
]


def _like_clause(patterns: list[str]) -> str:
    title_clauses = " OR ".join(f"LOWER(title) LIKE '{p}'" for p in patterns)
    summary_clauses = " OR ".join(
        f"LOWER(IFNULL(summary,'')) LIKE '{p}'" for p in patterns
    )
    return f"({title_clauses} OR {summary_clauses})"


def upgrade() -> None:
    for ticker, patterns in _TICKER_PATTERNS:
        where = _like_clause(patterns)
        op.execute(
            f"UPDATE news_articles SET ticker_tag = '{ticker}' "
            f"WHERE ticker_tag IS NULL AND ({where})"
        )


def downgrade() -> None:
    pass
