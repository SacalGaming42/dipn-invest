"""Shared Pydantic schemas used across multiple routers."""
from typing import Any
from pydantic import BaseModel


class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    per_page: int
