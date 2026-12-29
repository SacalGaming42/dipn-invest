"""Integration tests for watchlist CRUD endpoints."""
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "WL User", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_list_watchlists_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_list@test.com")
    resp = await client.get("/api/v1/watchlists", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


async def test_create_watchlist(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_create@test.com")
    resp = await client.post("/api/v1/watchlists", json={"name": "Portofoliu A"}, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Portofoliu A"
    assert "id" in data


async def test_create_watchlist_free_tier_limit(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_limit@test.com")
    await client.post("/api/v1/watchlists", json={"name": "WL1"}, headers=headers)
    resp = await client.post("/api/v1/watchlists", json={"name": "WL2"}, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "watchlist_limit_reached"


async def test_add_and_remove_ticker(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_ticker@test.com")
    wl = (await client.post("/api/v1/watchlists", json={"name": "Main"}, headers=headers)).json()
    wl_id = wl["id"]

    resp = await client.post(f"/api/v1/watchlists/{wl_id}/items", json={"ticker": "tlv"}, headers=headers)
    assert resp.status_code == 201
    item = resp.json()
    assert item["ticker"] == "TLV"
    item_id = item["id"]

    resp = await client.delete(f"/api/v1/watchlists/{wl_id}/items/{item_id}", headers=headers)
    assert resp.status_code == 204


async def test_reorder_item(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_reorder@test.com")
    wl = (await client.post("/api/v1/watchlists", json={"name": "R"}, headers=headers)).json()
    wl_id = wl["id"]
    item = (await client.post(f"/api/v1/watchlists/{wl_id}/items", json={"ticker": "snp"}, headers=headers)).json()
    item_id = item["id"]

    resp = await client.patch(f"/api/v1/watchlists/{wl_id}/items/{item_id}", json={"sort_order": 5}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["sort_order"] == 5


async def test_delete_watchlist(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_delete@test.com")
    wl = (await client.post("/api/v1/watchlists", json={"name": "Del"}, headers=headers)).json()
    resp = await client.delete(f"/api/v1/watchlists/{wl['id']}", headers=headers)
    assert resp.status_code == 204


async def test_watchlist_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_404@test.com")
    resp = await client.delete("/api/v1/watchlists/99999", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "watchlist_not_found"


async def test_remove_item_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "wl_item404@test.com")
    wl = (await client.post("/api/v1/watchlists", json={"name": "X"}, headers=headers)).json()
    resp = await client.delete(f"/api/v1/watchlists/{wl['id']}/items/99999", headers=headers)
    assert resp.status_code == 404
