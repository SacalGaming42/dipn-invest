"""Watchlist CRUD endpoints — issue #13.

Free tier: max 1 watchlist (403 on 2nd creation with upsell message).
Premium: unlimited.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_redis
from app.core.database import get_db
from app.models.watchlist import Watchlist, WatchlistItem
from app.schemas.watchlist import (
    WatchlistCreate,
    WatchlistItemAdd,
    WatchlistItemReorder,
    WatchlistItemsBulkReorder,
    WatchlistsBulkReorder,
    WatchlistResponse,
    WatchlistUpdate,
)

router = APIRouter(prefix="/watchlists", tags=["watchlists"])

FREE_TIER_MAX_WATCHLISTS = 1


async def _get_watchlist_or_404(
    watchlist_id: int, user_id: int, db: AsyncSession
) -> Watchlist:
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == user_id)
    )
    wl = result.scalar_one_or_none()
    if not wl:
        raise HTTPException(status_code=404, detail={"error": "watchlist_not_found", "code": "WL_404"})
    return wl


@router.get("", response_model=list[WatchlistResponse])
async def list_watchlists(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WatchlistResponse]:
    result = await db.execute(
        select(Watchlist)
        .where(Watchlist.user_id == current_user.id)
        .order_by(Watchlist.position)
        .options(selectinload(Watchlist.items))
    )
    return result.scalars().all()


@router.patch("/reorder", status_code=204)
async def reorder_watchlists(
    body: WatchlistsBulkReorder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(Watchlist).where(Watchlist.user_id == current_user.id)
    )
    user_watchlists = {wl.id: wl for wl in result.scalars().all()}

    if set(body.order) != set(user_watchlists.keys()):
        raise HTTPException(
            status_code=400,
            detail={"error": "order_mismatch", "code": "WL_ORDER_MISMATCH"},
        )

    for position, wl_id in enumerate(body.order):
        user_watchlists[wl_id].position = position

    await db.commit()


@router.post("", response_model=WatchlistResponse, status_code=201)
async def create_watchlist(
    body: WatchlistCreate,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistResponse:
    if current_user.subscription_tier == "free":
        count_result = await db.execute(
            select(func.count()).where(Watchlist.user_id == current_user.id)
        )
        if count_result.scalar_one() >= FREE_TIER_MAX_WATCHLISTS:
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "watchlist_limit_reached",
                    "code": "WL_LIMIT",
                    "message": "Upgrade to Premium for unlimited watchlists.",
                },
            )

    count_result = await db.execute(
        select(func.count()).where(Watchlist.user_id == current_user.id)
    )
    position = count_result.scalar_one()

    wl = Watchlist(user_id=current_user.id, name=body.name, position=position)
    db.add(wl)
    await db.commit()
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == wl.id).options(selectinload(Watchlist.items))
    )
    return result.scalar_one()


@router.patch("/{watchlist_id}", response_model=WatchlistResponse)
async def rename_watchlist(
    watchlist_id: int,
    body: WatchlistUpdate,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistResponse:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)
    wl.name = body.name
    await db.commit()
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == wl.id).options(selectinload(Watchlist.items))
    )
    return result.scalar_one()


@router.delete("/{watchlist_id}", status_code=204)
async def delete_watchlist(
    watchlist_id: int,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)
    await db.delete(wl)
    await db.commit()


@router.post("/{watchlist_id}/items", status_code=201)
async def add_ticker(
    watchlist_id: int,
    body: WatchlistItemAdd,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)

    count_result = await db.execute(
        select(func.count()).where(WatchlistItem.watchlist_id == wl.id)
    )
    sort_order = count_result.scalar_one()

    item = WatchlistItem(
        watchlist_id=wl.id,
        ticker=body.ticker.upper(),
        sort_order=sort_order,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "ticker": item.ticker, "sort_order": item.sort_order}


@router.delete("/{watchlist_id}/items/{item_id}", status_code=204)
async def remove_ticker(
    watchlist_id: int,
    item_id: int,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)
    result = await db.execute(
        select(WatchlistItem).where(WatchlistItem.id == item_id, WatchlistItem.watchlist_id == wl.id)
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail={"error": "item_not_found", "code": "ITEM_404"})
    await db.delete(item)
    await db.commit()


@router.patch("/{watchlist_id}/items/reorder", status_code=204)
async def reorder_items_bulk(
    watchlist_id: int,
    body: WatchlistItemsBulkReorder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)
    result = await db.execute(
        select(WatchlistItem).where(WatchlistItem.watchlist_id == wl.id)
    )
    items_by_id = {it.id: it for it in result.scalars().all()}
    if set(body.order) != set(items_by_id.keys()):
        raise HTTPException(
            status_code=400,
            detail={"error": "order_mismatch", "code": "WL_REORDER_MISMATCH"},
        )
    for index, item_id in enumerate(body.order):
        items_by_id[item_id].sort_order = index
    await db.commit()


@router.patch("/{watchlist_id}/items/{item_id}")
async def reorder_item(
    watchlist_id: int,
    item_id: int,
    body: WatchlistItemReorder,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    wl = await _get_watchlist_or_404(watchlist_id, current_user.id, db)
    result = await db.execute(
        select(WatchlistItem).where(WatchlistItem.id == item_id, WatchlistItem.watchlist_id == wl.id)
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail={"error": "item_not_found", "code": "ITEM_404"})
    item.sort_order = body.sort_order
    await db.commit()
    return {"id": item.id, "ticker": item.ticker, "sort_order": item.sort_order}
