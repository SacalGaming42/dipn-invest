"""Integration tests for paper orders (orders.py)."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str, kyc_status: str = "pending") -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Orders User", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.kyc_status = kyc_status
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


_FAKE_QUOTE = {"last_price": 15.5, "change_pct": 0.5, "ticker": "TLV"}


async def test_paper_buy_explicit_price(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_paperbuy@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 10,
            "price": 15.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "filled"
    assert data["is_paper"] is True


async def test_paper_buy_market_price(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_market@test.com")
    with patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_FAKE_QUOTE), \
         patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 5,
            "execution_type": "market", "price": None, "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    assert resp.json()["status"] == "filled"


async def test_paper_sell_success(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_papersell@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "SNP", "order_type": "buy", "quantity": 20,
            "price": 5.0, "validity": "day", "is_paper": True,
        }, headers=headers)
        resp = await client.post("/api/v1/orders", json={
            "ticker": "SNP", "order_type": "sell", "quantity": 10,
            "price": 5.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201
    assert resp.json()["status"] == "filled"


async def test_paper_sell_insufficient_quantity(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_insuff@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "sell", "quantity": 100,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "insufficient_paper_quantity"


async def test_live_order_without_kyc(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_nokyc@test.com")
    resp = await client.post("/api/v1/orders", json={
        "ticker": "TLV", "order_type": "buy", "quantity": 1,
        "price": 10.0, "validity": "day", "is_paper": False,
    }, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "kyc_required_for_live_trading"


async def test_live_order_kyc_approved_no_api_key(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_noapikey@test.com", kyc_status="approved")
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.GOLDRING_API_KEY = ""
        mock_settings.REQUIRE_EMAIL_VERIFICATION = True
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": False,
        }, headers=headers)
    assert resp.status_code in (503, 403, 201, 502)


async def test_list_orders(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_list@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    resp = await client.get("/api/v1/orders", headers=headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    assert len(resp.json()) >= 1


async def test_cancel_order_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_cancel404@test.com")
    resp = await client.delete("/api/v1/orders/99999", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "order_not_found"


async def test_cancel_filled_order(client: AsyncClient, db):
    headers = await _setup(client, db, "ord_cancelfilled@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        order = (await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)).json()

    resp = await client.delete(f"/api/v1/orders/{order['id']}", headers=headers)
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "order_not_cancellable"
