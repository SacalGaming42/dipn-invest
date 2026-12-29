"""News endpoints — issue #22 #270.

GET /api/v1/news?ticker=TLV&category=announcement&limit=20&page=1
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.news_article import NewsArticle
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/news", tags=["news"])

_VALID_CATEGORIES = {"announcement", "press_release", "general"}


@router.get("", response_model=PaginatedResponse)
async def list_news(
    ticker: Annotated[str | None, Query(max_length=16)] = None,
    category: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse:
    base_query = select(NewsArticle)
    count_query = select(func.count()).select_from(NewsArticle)

    if ticker:
        ticker_upper = ticker.upper()
        base_query = base_query.where(NewsArticle.ticker_tag == ticker_upper)
        count_query = count_query.where(NewsArticle.ticker_tag == ticker_upper)

    if category and category in _VALID_CATEGORIES:
        base_query = base_query.where(NewsArticle.category == category)
        count_query = count_query.where(NewsArticle.category == category)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    result = await db.execute(
        base_query
        .order_by(NewsArticle.published_at.is_(None), NewsArticle.published_at.desc(), NewsArticle.fetched_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    articles = result.scalars().all()

    items = [
        {
            "id": a.id,
            "title": a.title,
            "summary": a.summary,
            "source": a.source,
            "url": a.url,
            "ticker_tag": a.ticker_tag,
            "category": a.category,
            "published_at": a.published_at.isoformat() if a.published_at else None,
        }
        for a in articles
    ]

    return PaginatedResponse(items=items, total=total, page=page, per_page=limit)
