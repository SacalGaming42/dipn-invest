"""
Integration tests for #187 — rate limiting on auth endpoints.

Covers:
  - POST /auth/login: 6th request within 1 minute → 429 with Retry-After
  - 429 response includes correct error structure
  - Rate limit counter resets between independent test runs
"""
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register_and_verify(client: AsyncClient, db, email: str) -> None:
    payload = {"email": email, "password": "parola123", "full_name": "RL Test", "terms_accepted": True}
    await client.post("/api/v1/auth/register", json=payload)

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()


# ── Rate limit tests ──────────────────────────────────────────────────────────

async def test_login_rate_limit_returns_429(client: AsyncClient, db):
    """6th login request within 1 minute returns 429 with Retry-After header."""
    await _register_and_verify(client, db, "rl_login@test.com")
    creds = {"email": "rl_login@test.com", "password": "parola123"}

    for _ in range(5):
        resp = await client.post("/api/v1/auth/login", json=creds)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    resp = await client.post("/api/v1/auth/login", json=creds)
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    body = resp.json()
    assert body["error"] == "rate_limit_exceeded"
    assert body["code"] == "RATE_LIMIT_EXCEEDED"


async def test_login_rate_limit_resets_between_tests(client: AsyncClient, db):
    """Counter starts fresh each test — 5 logins must all succeed."""
    await _register_and_verify(client, db, "rl_reset@test.com")
    creds = {"email": "rl_reset@test.com", "password": "parola123"}

    for _ in range(5):
        resp = await client.post("/api/v1/auth/login", json=creds)
        assert resp.status_code == 200, f"Rate limit bled from previous test: {resp.text}"


async def test_forgot_password_rate_limit(client: AsyncClient, db):
    """4th forgot-password request within 1 hour returns 429."""
    await _register_and_verify(client, db, "rl_forgot@test.com")

    for _ in range(3):
        resp = await client.post("/api/v1/auth/forgot-password", json={"email": "rl_forgot@test.com"})
        assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"

    resp = await client.post("/api/v1/auth/forgot-password", json={"email": "rl_forgot@test.com"})
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
