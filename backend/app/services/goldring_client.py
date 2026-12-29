"""GoldRing broker API client (#204).

GOLDRING_MOCK_MODE=True (default): all calls go through MockGoldringClient —
80 % fill / 20 % reject, deterministic in CI via random.seed(0) fixture.
GOLDRING_MOCK_MODE=False: real HTTPS calls with 3× exponential backoff.
"""
import asyncio
import json
import logging
import random
import uuid
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

GOLDRING_BASE_URL = "https://api.goldring.ro/v1"


class GoldringError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class GoldringUnavailableError(GoldringError):
    """Raised after 3 failed retry attempts — caller should return 502."""


# ── Mock client ───────────────────────────────────────────────────────────────

class MockGoldringClient:
    """Deterministic-in-CI mock: random.seed(0) in conftest forces 80/20 path."""

    def _should_fill(self) -> bool:
        return random.random() < 0.8

    async def place_order(self, **kwargs: Any) -> dict[str, Any]:
        await asyncio.sleep(0)  # yield to event loop (no real delay in tests)
        if self._should_fill():
            return {
                "orderId": f"MOCK-{uuid.uuid4().hex[:8].upper()}",
                "status": "open",
                "symbol": kwargs.get("ticker", ""),
            }
        raise GoldringError("Insufficient market liquidity", status_code=422)

    async def cancel_order(self, **kwargs: Any) -> dict[str, Any]:
        await asyncio.sleep(0)
        return {"status": "cancelled", "goldring_order_id": kwargs.get("goldring_order_id")}


_mock_client = MockGoldringClient()


# ── Real HTTP client with retry ────────────────────────────────────────────────

async def _http_place_order(api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    timeout = settings.GOLDRING_TIMEOUT_SECONDS
    for attempt in range(1, 4):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    f"{GOLDRING_BASE_URL}/orders",
                    json=payload,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                )
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise GoldringError(exc.response.text, status_code=exc.response.status_code) from exc
            logger.warning("GoldRing place_order attempt %d/%d HTTP %s", attempt, 3, exc.response.status_code)
            if attempt < 3:
                await asyncio.sleep(2 ** (attempt - 1))
        except httpx.RequestError as exc:
            logger.warning("GoldRing place_order attempt %d/%d request error: %s", attempt, 3, exc)
            if attempt < 3:
                await asyncio.sleep(2 ** (attempt - 1))
    raise GoldringUnavailableError("GoldRing unavailable after 3 retries")


async def _http_cancel_order(api_key: str, goldring_order_id: str) -> dict[str, Any]:
    timeout = settings.GOLDRING_TIMEOUT_SECONDS
    for attempt in range(1, 4):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.delete(
                    f"{GOLDRING_BASE_URL}/orders/{goldring_order_id}",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise GoldringError(exc.response.text, status_code=exc.response.status_code) from exc
            logger.warning("GoldRing cancel_order attempt %d/%d HTTP %s", attempt, 3, exc.response.status_code)
            if attempt < 3:
                await asyncio.sleep(2 ** (attempt - 1))
        except httpx.RequestError as exc:
            logger.warning("GoldRing cancel_order attempt %d/%d request error: %s", attempt, 3, exc)
            if attempt < 3:
                await asyncio.sleep(2 ** (attempt - 1))
    raise GoldringUnavailableError("GoldRing unavailable after 3 retries")


# ── Public API ─────────────────────────────────────────────────────────────────

async def place_order(
    *,
    api_key: str,
    ticker: str,
    order_type: str,
    quantity: int,
    price: float | None,
    validity: str,
) -> dict[str, Any]:
    if settings.GOLDRING_MOCK_MODE:
        return await _mock_client.place_order(
            ticker=ticker, order_type=order_type, quantity=quantity, price=price
        )
    payload: dict[str, Any] = {
        "symbol": ticker,
        "side": order_type,
        "quantity": quantity,
        "validity": validity,
        "type": "limit" if price is not None else "market",
    }
    if price is not None:
        payload["price"] = price
    return await _http_place_order(api_key, payload)


async def cancel_order(*, api_key: str, goldring_order_id: str) -> dict[str, Any]:
    if settings.GOLDRING_MOCK_MODE:
        return await _mock_client.cancel_order(goldring_order_id=goldring_order_id)
    return await _http_cancel_order(api_key, goldring_order_id)
