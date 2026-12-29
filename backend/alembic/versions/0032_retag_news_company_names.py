"""Retag news_articles with company-name aliases — fixes #162 / #180.

Revision ID: 0032
Revises: 0031
Create Date: 2026-05-31

Migration 0019 back-filled ticker_tag using simple LIKE patterns on ticker
symbols. With the improved tagger (company name aliases loaded from
content/companies/*.json), many articles that mention "Banca Transilvania"
or "OMV Petrom" can now be correctly tagged TLV / SNP.

Only updates rows where ticker_tag IS NULL — idempotent.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0032"
down_revision: Union[str, None] = "0031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (ticker, [LIKE patterns matched against LOWER(title) or LOWER(summary)])
#
# Company-name aliases ONLY — deliberately no bare ticker-symbol tokens.
# A one-shot bulk backfill must favour precision over recall: bare symbols
# collide with ordinary words and would mass-mis-tag rows that can never be
# un-tagged cleanly. Concretely, "% el %" matches the Romanian pronoun "el"
# (he), "% one %" matches the English word, and "% cote %" matches "cote"
# (de piață). The runtime tagger in news_feed.py still picks up symbol
# mentions on newly-fetched articles going forward.
#
# Order matters: TEL ("transelectrica") is listed before EL ("electrica")
# because the latter is a substring of the former, and rows are only updated
# while ticker_tag IS NULL — so TEL claims its rows first.
_PATTERNS = [
    ("TLV",  ["%banca transilvania%"]),
    ("SNP",  ["%omv petrom%", "% petrom %"]),
    ("SNG",  ["%romgaz%"]),
    ("TGN",  ["%transgaz%"]),
    ("BRD",  ["%brd groupe%", "%brd - groupe%"]),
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


def _where(patterns: list[str]) -> str:
    clauses = []
    for p in patterns:
        clauses.append(f"LOWER(title) LIKE '{p}'")
        clauses.append(f"LOWER(IFNULL(summary,'')) LIKE '{p}'")
    return "(" + " OR ".join(clauses) + ")"


def upgrade() -> None:
    for ticker, patterns in _PATTERNS:
        op.execute(
            f"UPDATE news_articles SET ticker_tag = '{ticker}' "
            f"WHERE ticker_tag IS NULL AND {_where(patterns)}"
        )


def downgrade() -> None:
    pass
