"""Integration tests for subscription endpoints."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Sub User", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_list_plans_public(client: AsyncClient):
    resp = await client.get("/api/v1/subscriptions/plans")
    assert resp.status_code == 200
    plans = resp.json()
    assert len(plans) == 2
    tiers = {p["tier"] for p in plans}
    assert tiers == {"free", "premium"}


async def test_get_my_subscription(client: AsyncClient, db):
    headers = await _setup(client, db, "sub_me@test.com")
    resp = await client.get("/api/v1/subscriptions/me", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["tier"] == "free"


async def test_upgrade_monthly(client: AsyncClient, db):
    headers = await _setup(client, db, "sub_upgrade@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post(
            "/api/v1/subscriptions/upgrade",
            json={"billing_cycle": "monthly"},
            headers=headers,
        )
    assert resp.status_code == 201
    data = resp.json()
    assert data["tier"] == "premium"
    assert data["billing_cycle"] == "monthly"


async def test_upgrade_yearly(client: AsyncClient, db):
    headers = await _setup(client, db, "sub_yearly@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post(
            "/api/v1/subscriptions/upgrade",
            json={"billing_cycle": "yearly"},
            headers=headers,
        )
    assert resp.status_code == 201
    assert resp.json()["billing_cycle"] == "yearly"


async def test_upgrade_already_premium(client: AsyncClient, db):
    headers = await _setup(client, db, "sub_alreadyprem@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/subscriptions/upgrade", json={"billing_cycle": "monthly"}, headers=headers)
        resp = await client.post("/api/v1/subscriptions/upgrade", json={"billing_cycle": "monthly"}, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "already_premium"


async def test_list_invoices(client: AsyncClient, db):
    headers = await _setup(client, db, "sub_inv@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        await client.post("/api/v1/subscriptions/upgrade", json={"billing_cycle": "monthly"}, headers=headers)

    resp = await client.get("/api/v1/invoices", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
