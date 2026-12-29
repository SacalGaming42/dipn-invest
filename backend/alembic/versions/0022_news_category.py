"""add category column to news_articles + backfill — issue #270

Revision ID: 0022
Revises: 0021
Create Date: 2026-05-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: Union[str, None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CATEGORY_ENUM = sa.Enum("announcement", "press_release", "general", name="news_category")


def upgrade() -> None:
    _CATEGORY_ENUM.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "news_articles",
        sa.Column("category", _CATEGORY_ENUM, nullable=False, server_default="general"),
    )
    op.create_index("ix_news_articles_category", "news_articles", ["category"])

    # Backfill: sources with 'BVB' in name → announcement
    op.execute(
        "UPDATE news_articles SET category = 'announcement' WHERE source LIKE '%BVB%' OR url LIKE '%bvb.ro%'"
    )
    # press_release hint: investor-relation or corporate sites
    op.execute(
        "UPDATE news_articles SET category = 'press_release' WHERE url LIKE '%corporate%' OR url LIKE '%investitori%' OR url LIKE '%rapoarte%'"
    )


def downgrade() -> None:
    op.drop_index("ix_news_articles_category", "news_articles")
    op.drop_column("news_articles", "category")
    op.execute("DROP TYPE IF EXISTS news_category")
