"""Integration tests for education endpoints."""
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.education import EducationModule
from app.models.users import User


async def _setup(client: AsyncClient, db, email: str, tier: str = "free") -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Edu User", "terms_accepted": True,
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


async def _seed_module(db, slug: str = "intro-bvb", content_type: str = "basic") -> EducationModule:
    module = EducationModule(
        title="Introducere BVB",
        slug=slug,
        content_type=content_type,
        order_index=1,
    )
    db.add(module)
    await db.commit()
    await db.refresh(module)
    return module


async def test_list_modules_empty(client: AsyncClient, db):
    headers = await _setup(client, db, "edu_list@test.com")
    resp = await client.get("/api/v1/education/modules", headers=headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_module_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "edu_404@test.com")
    resp = await client.get("/api/v1/education/modules/nonexistent-slug", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "module_not_found"


async def test_get_module_content_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "edu_cnt404@test.com")
    resp = await client.get("/api/v1/education/modules/nonexistent/content", headers=headers)
    assert resp.status_code == 404


async def test_mark_progress_module_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "edu_prog404@test.com")
    resp = await client.post("/api/v1/education/modules/nonexistent/progress", json={}, headers=headers)
    assert resp.status_code in (401, 404, 422)


async def test_list_modules_with_data(client: AsyncClient, db):
    await _seed_module(db, slug="intro-bvb-test")
    headers = await _setup(client, db, "edu_listdata@test.com")
    resp = await client.get("/api/v1/education/modules", headers=headers)
    assert resp.status_code == 200
    modules = resp.json()
    slugs = [m["slug"] for m in modules]
    assert "intro-bvb-test" in slugs


async def test_get_module_by_slug(client: AsyncClient, db):
    await _seed_module(db, slug="intro-bvb-get")
    headers = await _setup(client, db, "edu_getmod@test.com")
    resp = await client.get("/api/v1/education/modules/intro-bvb-get", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["slug"] == "intro-bvb-get"


async def test_get_premium_module_blocked_for_free(client: AsyncClient, db):
    await _seed_module(db, slug="advanced-bvb", content_type="advanced")
    headers = await _setup(client, db, "edu_blocked@test.com", tier="free")
    resp = await client.get("/api/v1/education/modules/advanced-bvb", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "premium_required"


async def test_mark_progress_creates_and_updates(client: AsyncClient, db):
    module = await _seed_module(db, slug="intro-progress")
    headers = await _setup(client, db, "edu_progress@test.com")

    resp = await client.post(
        f"/api/v1/education/modules/{module.slug}/progress",
        json={"quiz_score": 85.0},
        headers=headers,
    )
    assert resp.status_code == 204

    resp = await client.post(
        f"/api/v1/education/modules/{module.slug}/progress",
        json={"quiz_score": 90.0},
        headers=headers,
    )
    assert resp.status_code == 204
