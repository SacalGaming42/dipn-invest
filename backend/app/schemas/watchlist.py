"""Pydantic schemas for watchlist endpoints — issue #13."""
from pydantic import BaseModel, Field


class WatchlistItemResponse(BaseModel):
    id: int
    ticker: str
    sort_order: int
    model_config = {"from_attributes": True}


class WatchlistResponse(BaseModel):
    id: int
    name: str
    position: int
    items: list[WatchlistItemResponse] = Field(default_factory=list)
    model_config = {"from_attributes": True}


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class WatchlistUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class WatchlistItemAdd(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)


class WatchlistItemReorder(BaseModel):
    sort_order: int = Field(ge=0)


class WatchlistItemsBulkReorder(BaseModel):
    order: list[int] = Field(min_length=1, description="Item IDs in desired display order")


class WatchlistsBulkReorder(BaseModel):
    order: list[int] = Field(min_length=1, description="Watchlist IDs in desired display order")
