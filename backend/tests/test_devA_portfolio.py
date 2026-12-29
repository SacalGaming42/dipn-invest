"""Integration tests for portfolio endpoints."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Portfolio User", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


_FAKE_QUOTE = {"last_price": 20.0, "change_pct": 1.2}


async def test_holdings_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_empty@test.com")
    resp = await client.get("/api/v1/portfolio/holdings", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


async def test_summary_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_summary@test.com")
    resp = await client.get("/api/v1/portfolio/summary", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_value"] == 0.0


async def test_paper_reset(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_reset@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 5,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    resp = await client.post("/api/v1/portfolio/paper/reset", headers=headers)
    assert resp.status_code == 204

    holdings = (await client.get("/api/v1/portfolio/holdings?is_paper=true", headers=headers)).json()
    assert holdings == []


async def test_dividends_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_div@test.com")
    resp = await client.get("/api/v1/portfolio/dividends", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_holdings_with_paper_position(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_holding@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "BRD", "order_type": "buy", "quantity": 3,
            "price": 12.0, "validity": "day", "is_paper": True,
        }, headers=headers)

    with patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_FAKE_QUOTE):
        resp = await client.get("/api/v1/portfolio/holdings?is_paper=true", headers=headers)
    assert resp.status_code == 200
    holdings = resp.json()
    assert len(holdings) == 1
    assert holdings[0]["ticker"] == "BRD"


async def test_summary_with_holdings(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_summhold@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/orders", json={
            "ticker": "FP", "order_type": "buy", "quantity": 10,
            "price": 8.0, "validity": "day", "is_paper": True,
        }, headers=headers)

    with patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_FAKE_QUOTE):
        resp = await client.get("/api/v1/portfolio/summary?is_paper=true", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_value"] > 0


async def test_risk_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "pf_risk@test.com")
    resp = await client.get("/api/v1/portfolio/risk", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["holdings_count"] == 0
