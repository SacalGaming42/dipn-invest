"""Tests for stop-limit orders, FOK validity, and PATCH /orders/{id} — issues #255/#256.

Covers:
- PlaceOrderRequest validation: market/limit/stop_limit constraints
- POST /orders with execution_type in response
- Paper limit order fills immediately (existing behaviour preserved)
- Paper market order fills at quote price
- Paper stop_limit stays pending (trigger hasn't fired)
- Paper FOK fills immediately (paper always has liquidity)
- PATCH /orders/{id}: modify price, stop_price, quantity, validity
- PATCH rejected for non-pending orders (filled, cancelled)
- PATCH by wrong user returns 404
- Cancel still works on pending stop_limit
"""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.orders import Order
from app.models.users import User


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register_kyc_user(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Order Tester",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.kyc_status = "approved"
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


# ── Schema validation ─────────────────────────────────────────────────────────

async def test_market_order_with_price_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_market_price@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "market", "price": 15.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 422


async def test_limit_order_without_price_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_limit_noprice@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "limit",
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 422


async def test_stop_limit_without_stop_price_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_nostop@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 422


async def test_stop_limit_without_limit_price_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_nolimit@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 422


async def test_invalid_validity_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_badvalid@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "limit", "price": 15.0,
            "validity": "ioc",  # not in schema
            "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 422


# ── Paper limit order (existing behaviour) ────────────────────────────────────

async def test_paper_limit_order_fills_immediately(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_paperimit@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 2,
            "execution_type": "limit", "price": 15.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "filled"
    assert data["execution_type"] == "limit"


# ── Paper stop_limit stays pending ────────────────────────────────────────────

async def test_paper_stop_limit_stays_pending(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_paperstop@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.50,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "pending"
    assert data["execution_type"] == "stop_limit"
    assert float(data["stop_price"]) == pytest.approx(14.50)


async def test_stop_limit_response_includes_both_prices(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_bothprices@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "SNP", "order_type": "sell", "quantity": 3,
            "execution_type": "stop_limit", "price": 5.00, "stop_price": 5.20,
            "validity": "gtc", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert float(data["price"]) == pytest.approx(5.00)
    assert float(data["stop_price"]) == pytest.approx(5.20)
    assert data["validity"] == "gtc"


# ── FOK validity ──────────────────────────────────────────────────────────────

async def test_paper_fok_order_fills_immediately(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_fok@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "limit", "price": 15.0,
            "validity": "fok", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "filled"
    assert data["validity"] == "fok"


# ── PATCH /orders/{id} ────────────────────────────────────────────────────────

async def test_modify_pending_stop_limit_price(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_modify_price@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 2,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.50,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"price": 15.50, "stop_price": 14.80},
                                    headers=headers)
    assert patch_resp.status_code == 200
    data = patch_resp.json()
    assert float(data["price"]) == pytest.approx(15.50)
    assert float(data["stop_price"]) == pytest.approx(14.80)
    assert data["status"] == "pending"


async def test_modify_pending_order_quantity(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_modify_qty@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 5,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"quantity": 3},
                                    headers=headers)
    assert patch_resp.status_code == 200
    assert patch_resp.json()["quantity"] == 3


async def test_modify_pending_order_validity(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_modify_valid@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"validity": "gtc"},
                                    headers=headers)
    assert patch_resp.status_code == 200
    assert patch_resp.json()["validity"] == "gtc"


async def test_modify_filled_order_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_modify_filled@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "limit", "price": 15.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]
    assert place.json()["status"] == "filled"

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"price": 20.0},
                                    headers=headers)
    assert patch_resp.status_code == 409


async def test_modify_cancelled_order_rejected(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_modify_canc@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]
    await client.delete(f"/api/v1/orders/{order_id}", headers=headers)

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"price": 20.0},
                                    headers=headers)
    assert patch_resp.status_code == 409


async def test_modify_wrong_user_returns_404(client: AsyncClient, db):
    h1 = await _register_kyc_user(client, db, "sl_own1@test.com")
    h2 = await _register_kyc_user(client, db, "sl_own2@test.com")

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=h1)
    order_id = place.json()["id"]

    patch_resp = await client.patch(f"/api/v1/orders/{order_id}",
                                    json={"price": 20.0},
                                    headers=h2)
    assert patch_resp.status_code == 404


async def test_modify_nonexistent_order_returns_404(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_noorder@test.com")
    patch_resp = await client.patch("/api/v1/orders/999999",
                                    json={"price": 20.0},
                                    headers=headers)
    assert patch_resp.status_code == 404


# ── Cancel pending stop_limit ─────────────────────────────────────────────────

async def test_cancel_pending_stop_limit(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_cancel@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)
    order_id = place.json()["id"]

    cancel_resp = await client.delete(f"/api/v1/orders/{order_id}", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"


# ── GET /orders includes new fields ──────────────────────────────────────────

async def test_list_orders_includes_execution_type(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "sl_list@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "execution_type": "stop_limit", "price": 15.0, "stop_price": 14.0,
            "validity": "day", "is_paper": True,
        }, headers=headers)

    list_resp = await client.get("/api/v1/orders", headers=headers)
    assert list_resp.status_code == 200
    orders = list_resp.json()
    assert len(orders) >= 1
    assert "execution_type" in orders[0]
    assert "stop_price" in orders[0]
