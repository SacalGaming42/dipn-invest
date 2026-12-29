"""
Integration tests for #189 — session metadata (user_agent, ip_address, device_name).

Covers:
  - login captures user_agent from User-Agent header
  - login captures ip_address from client host
  - GET /me/sessions returns user_agent, ip_address, device_name
  - _parse_user_agent produces correct device_name for 5 common UA strings
  - Sessions without user_agent return device_name = None
"""
import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User
from app.models.refresh_tokens import RefreshToken
from app.schemas.account import _parse_user_agent


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register_verify_login(client: AsyncClient, db, email: str, ua: str | None = None) -> tuple[str, dict]:
    payload = {"email": email, "password": "parola123", "full_name": "Test User", "terms_accepted": True}
    await client.post("/api/v1/auth/register", json=payload)

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    headers = {}
    if ua is not None:
        headers["User-Agent"] = ua
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"}, headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["access_token"], data


# ── Capture at login ──────────────────────────────────────────────────────────

async def test_login_captures_user_agent(client: AsyncClient, db):
    """Login stores user_agent from the User-Agent header on the RefreshToken row."""
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0"
    await _register_verify_login(client, db, "sm_ua@test.com", ua=ua)

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == (
                await db.execute(select(User.id).where(User.email == "sm_ua@test.com"))
            ).scalar_one()
        )
    )
    token = result.scalar_one()
    assert token.user_agent == ua


async def test_login_captures_ip_address(client: AsyncClient, db):
    """Login stores a non-None ip_address on the RefreshToken row."""
    access_token, _ = await _register_verify_login(client, db, "sm_ip@test.com")

    user_result = await db.execute(select(User.id).where(User.email == "sm_ip@test.com"))
    user_id = user_result.scalar_one()

    result = await db.execute(select(RefreshToken).where(RefreshToken.user_id == user_id))
    token = result.scalar_one()
    assert token.ip_address is not None


async def test_sessions_endpoint_returns_user_agent_and_ip(client: AsyncClient, db):
    """GET /me/sessions includes user_agent and ip_address in each session."""
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0"
    access_token, _ = await _register_verify_login(client, db, "sm_sess@test.com", ua=ua)

    resp = await client.get("/api/v1/auth/me/sessions", headers={"Authorization": f"Bearer {access_token}"})
    assert resp.status_code == 200
    session = resp.json()[0]
    assert session["user_agent"] == ua
    assert session["ip_address"] is not None
    assert "device_name" in session


async def test_sessions_endpoint_returns_device_name(client: AsyncClient, db):
    """GET /me/sessions computes device_name from the stored user_agent."""
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0"
    access_token, _ = await _register_verify_login(client, db, "sm_dn@test.com", ua=ua)

    resp = await client.get("/api/v1/auth/me/sessions", headers={"Authorization": f"Bearer {access_token}"})
    session = resp.json()[0]
    assert session["device_name"] == "Mac · Chrome"


# ── _parse_user_agent unit tests ──────────────────────────────────────────────

@pytest.mark.parametrize("ua,expected", [
    (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
        "iPhone · Safari",
    ),
    (
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 Mobile Safari/537.36 Chrome/120.0",
        "Android · Chrome",
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
        "Mac · Chrome",
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0",
        "Windows · Firefox",
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
        "Linux · Chrome",
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36 Edg/120.0.0.0",
        "Windows · Edge",
    ),
])
async def test_parse_user_agent(ua: str, expected: str):
    """_parse_user_agent returns the correct friendly label for common UA strings."""
    assert _parse_user_agent(ua) == expected


async def test_session_without_user_agent_has_null_device_name(client: AsyncClient, db):
    """Sessions stored without a user_agent header return device_name = None."""
    access_token, _ = await _register_verify_login(client, db, "sm_noua@test.com", ua=None)

    # Manually clear user_agent on the stored token to simulate legacy row
    user_result = await db.execute(select(User.id).where(User.email == "sm_noua@test.com"))
    user_id = user_result.scalar_one()
    result = await db.execute(select(RefreshToken).where(RefreshToken.user_id == user_id))
    token = result.scalar_one()
    token.user_agent = None
    await db.commit()

    resp = await client.get("/api/v1/auth/me/sessions", headers={"Authorization": f"Bearer {access_token}"})
    session = resp.json()[0]
    assert session["device_name"] is None
