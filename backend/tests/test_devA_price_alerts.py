"""Integration tests for price alerts CRUD."""
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str, tier: str = "free") -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Alert User", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.subscription_tier = tier
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_list_alerts_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "alert_list@test.com", "premium")
    resp = await client.get("/api/v1/alerts", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


async def test_create_alert_free_tier_blocked(client: AsyncClient, db):
    headers = await _setup(client, db, "alert_free@test.com", "free")
    resp = await client.post("/api/v1/alerts", json={
        "ticker": "TLV", "threshold": 20.0, "direction": "above",
    }, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "premium_required"


async def test_create_alert_premium(client: AsyncClient, db):
    headers = await _setup(client, db, "alert_prem@test.com", "premium")
    resp = await client.post("/api/v1/alerts", json={
        "ticker": "TLV", "threshold": 20.0, "direction": "above",
    }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["ticker"] == "TLV"
    assert data["is_active"] is True


async def test_delete_alert(client: AsyncClient, db):
    headers = await _setup(client, db, "alert_del@test.com", "premium")
    alert = (await client.post("/api/v1/alerts", json={
        "ticker": "SNP", "threshold": 5.0, "direction": "below",
    }, headers=headers)).json()

    resp = await client.delete(f"/api/v1/alerts/{alert['id']}", headers=headers)
    assert resp.status_code == 204


async def test_delete_alert_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "alert_404@test.com", "premium")
    resp = await client.delete("/api/v1/alerts/99999", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "alert_not_found"
