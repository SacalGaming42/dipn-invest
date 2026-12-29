from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator


class PlaceOrderRequest(BaseModel):
    ticker: str
    order_type: Literal["buy", "sell"]
    quantity: int
    execution_type: Literal["market", "limit", "stop_limit"] = "limit"
    price: float | None = None       # limit price (required for limit/stop_limit)
    stop_price: float | None = None  # trigger price (required for stop_limit)
    validity: Literal["day", "gtc", "fok"] = "day"
    is_paper: bool = True
    idempotency_key: str | None = None

    @field_validator("ticker")
    @classmethod
    def ticker_upper(cls, v: str) -> str:
        return v.upper().strip()

    @field_validator("quantity")
    @classmethod
    def positive_quantity(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("quantity must be positive")
        return v

    @field_validator("price")
    @classmethod
    def positive_price(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("price must be positive")
        return v

    @field_validator("stop_price")
    @classmethod
    def positive_stop_price(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("stop_price must be positive")
        return v

    @model_validator(mode="after")
    def validate_execution_constraints(self) -> "PlaceOrderRequest":
        if self.execution_type == "market":
            if self.price is not None:
                raise ValueError("market orders must not specify a price")
        elif self.execution_type == "limit":
            if self.price is None:
                raise ValueError("limit orders require a price")
        elif self.execution_type == "stop_limit":
            if self.price is None:
                raise ValueError("stop_limit orders require a limit price")
            if self.stop_price is None:
                raise ValueError("stop_limit orders require a stop_price")
        return self


class ModifyOrderRequest(BaseModel):
    """PATCH /orders/{id} — update a pending order's parameters."""
    price: float | None = None
    stop_price: float | None = None
    quantity: int | None = None
    validity: Literal["day", "gtc", "fok"] | None = None

    @field_validator("price")
    @classmethod
    def positive_price(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("price must be positive")
        return v

    @field_validator("stop_price")
    @classmethod
    def positive_stop_price(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("stop_price must be positive")
        return v

    @field_validator("quantity")
    @classmethod
    def positive_quantity(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("quantity must be positive")
        return v


class OrderResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    user_id: int
    ticker: str
    order_type: str
    execution_type: str
    quantity: int
    price: float | None
    stop_price: float | None = None
    status: str
    validity: str
    is_paper: bool
    goldring_order_id: str | None
    idempotency_key: str | None
    created_at: datetime
    updated_at: datetime | None
