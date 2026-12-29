"""Integration tests — Google OAuth E2E (#164).

Covers:
- GET /auth/oauth/google/start: returns Google URL when configured, 503 when not
- POST /auth/oauth/google/callback: new user created + JWT returned
- POST /auth/oauth/google/callback: existing email account linked via google_id
- POST /auth/oauth/google/callback: returning user (google_id already set) logs in
- POST /auth/oauth/google/callback: invalid state → 400
- POST /auth/oauth/google/callback: state is one-time-use (anti-replay) → 400 on replay

All Google API calls are mocked — no real HTTP to accounts.google.com.
"""
import pytest
import pytest_asyncio
import fakeredis.aioredis as _fakeredis
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User
from app.api.deps import get_redis


# ── FakeRedis fixture ─────────────────────────────────────────────────────────

@pytest_asyncio.fixture(autouse=True)
async def _fake_redis(client):
    """Inject a FakeRedis so OAuth state storage works without a real Redis server.

    Depends on `client` so it runs after the db override is in place, then adds
    the redis override on top. The `client` fixture clears all overrides on teardown.
    """
    from app.main import app
    fake_r = _fakeredis.FakeRedis(decode_responses=True)

    async def _get_redis():
        yield fake_r

    app.dependency_overrides[get_redis] = _get_redis
    yield fake_r


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _seed_state(fake_r, state: str) -> None:
    await fake_r.set(f"oauth:state:{state}", "1", ex=600)


_GOOGLE_USER_NEW = {
    "sub": "google-uid-new-001",
    "email_verified": True,
    "email": "oauth_new@test.com",
    "name": "OAuth New User",
}

_GOOGLE_USER_LINK = {
    "sub": "google-uid-link-002",
    "email_verified": True,
    "email": "oauth_link@test.com",
    "name": "Existing User",
}

_GOOGLE_USER_RETURN = {
    "sub": "google-uid-return-003",
    "email_verified": True,
    "email": "oauth_return@test.com",
    "name": "Returning User",
}


# ── /auth/oauth/google/start ──────────────────────────────────────────────────

async def test_oauth_start_returns_google_url(client: AsyncClient, _fake_redis):
    """Start endpoint returns a Google accounts URL when client_id is configured."""
    with patch("app.api.oauth.settings") as mock_s, \
         patch("app.api.oauth.build_auth_url", return_value="https://accounts.google.com/o/oauth2/v2/auth?fake=1"):
        mock_s.GOOGLE_OAUTH_CLIENT_ID = "test-client-id"
        resp = await client.get("/api/v1/auth/oauth/google/start")

    assert resp.status_code == 200
    data = resp.json()
    assert "url" in data
    assert "accounts.google.com" in data["url"]


async def test_oauth_start_503_when_unconfigured(client: AsyncClient, _fake_redis):
    """Start endpoint returns 503 when GOOGLE_OAUTH_CLIENT_ID is empty (env not set)."""
    with patch("app.api.oauth.settings") as mock_s:
        mock_s.GOOGLE_OAUTH_CLIENT_ID = ""
        resp = await client.get("/api/v1/auth/oauth/google/start")

    assert resp.status_code == 503
    assert resp.json()["detail"]["error"] == "google_oauth_not_configured"


# ── /auth/oauth/google/callback — new user ────────────────────────────────────

async def test_oauth_callback_new_user_creates_account(client: AsyncClient, db, _fake_redis):
    """Callback with an unknown google_id creates a new user and returns JWT tokens."""
    state = "state-new-user"
    await _seed_state(_fake_redis, state)

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok-a"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=_GOOGLE_USER_NEW)):
        resp = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "auth-code-new", "state": state,
        })

    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data

    result = await db.execute(select(User).where(User.email == "oauth_new@test.com"))
    user = result.scalar_one()
    assert user.google_id == "google-uid-new-001"
    assert user.email_verified is True
    assert user.password_hash is None  # Google-only — no password set


async def test_oauth_callback_new_user_full_name_copied(client: AsyncClient, db, _fake_redis):
    """Full name from Google profile is stored on the new user row."""
    state = "state-fullname"
    await _seed_state(_fake_redis, state)

    google_user = {
        "sub": "google-uid-fname-010",
    "email_verified": True,
        "email": "oauth_fname@test.com",
        "name": "Fname From Google",
    }
    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=google_user)):
        resp = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-fn", "state": state,
        })

    assert resp.status_code == 200
    result = await db.execute(select(User).where(User.email == "oauth_fname@test.com"))
    user = result.scalar_one()
    assert user.full_name == "Fname From Google"


# ── /auth/oauth/google/callback — link existing account ──────────────────────

async def test_oauth_callback_links_existing_email_account(client: AsyncClient, db, _fake_redis):
    """Callback for an email that already has a password account links google_id to it."""
    # Register via normal flow first
    await client.post("/api/v1/auth/register", json={
        "email": "oauth_link@test.com",
        "password": "parola123",
        "full_name": "Existing User",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == "oauth_link@test.com"))
    existing = result.scalar_one()
    assert existing.google_id is None
    # Auto-link requires the local account to have proven email ownership.
    existing.email_verified = True
    await db.commit()

    state = "state-link-existing"
    await _seed_state(_fake_redis, state)

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok-b"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=_GOOGLE_USER_LINK)):
        resp = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "auth-code-link", "state": state,
        })

    assert resp.status_code == 200
    assert "access_token" in resp.json()

    await db.refresh(existing)
    assert existing.google_id == "google-uid-link-002"
    # Password account still intact
    assert existing.password_hash is not None


# ── /auth/oauth/google/callback — returning user ──────────────────────────────

async def test_oauth_callback_returning_user_no_duplicate(client: AsyncClient, db, _fake_redis):
    """A second OAuth login with the same google_id reuses the existing user row."""
    state1 = "state-return-1"
    await _seed_state(_fake_redis, state1)

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok-c"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=_GOOGLE_USER_RETURN)):
        r1 = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-ret-1", "state": state1,
        })
    assert r1.status_code == 200

    state2 = "state-return-2"
    await _seed_state(_fake_redis, state2)

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok-d"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=_GOOGLE_USER_RETURN)):
        r2 = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-ret-2", "state": state2,
        })
    assert r2.status_code == 200

    result = await db.execute(select(User).where(User.email == "oauth_return@test.com"))
    rows = result.scalars().all()
    assert len(rows) == 1, "No duplicate user should be created on second OAuth login"


# ── /auth/oauth/google/callback — CSRF / anti-replay ─────────────────────────

async def test_oauth_callback_invalid_state_returns_400(client: AsyncClient, _fake_redis):
    """Callback with a state that was never issued is rejected."""
    resp = await client.post("/api/v1/auth/oauth/google/callback", json={
        "code": "some-code",
        "state": "totally-unknown-state",
    })
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "invalid_oauth_state"


async def test_oauth_callback_state_is_one_time_use(client: AsyncClient, db, _fake_redis):
    """State token is deleted after first use — replay with the same state is rejected."""
    state = "state-one-time"
    await _seed_state(_fake_redis, state)

    google_user = {
        "sub": "google-uid-replay-020",
    "email_verified": True,
        "email": "oauth_replay@test.com",
        "name": "Replay Test",
    }

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=google_user)):
        r1 = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-replay", "state": state,
        })
    assert r1.status_code == 200

    # Replay with the same state
    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(return_value=google_user)):
        r2 = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-replay", "state": state,
        })
    assert r2.status_code == 400
    assert r2.json()["detail"]["error"] == "invalid_oauth_state"


# ── Google token-exchange / userinfo failure paths ────────────────────────────

async def test_oauth_callback_google_token_exchange_failure(client: AsyncClient, _fake_redis):
    """If Google rejects the code exchange, callback returns 400."""
    state = "state-tok-fail"
    await _seed_state(_fake_redis, state)

    async def _boom(**_):
        raise RuntimeError("Google token exchange failed")

    with patch("app.api.oauth.exchange_code", new=AsyncMock(side_effect=RuntimeError("token fail"))):
        resp = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "bad-code", "state": state,
        })
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "google_token_exchange_failed"


async def test_oauth_callback_google_userinfo_failure(client: AsyncClient, _fake_redis):
    """If Google userinfo fetch fails, callback returns 400."""
    state = "state-info-fail"
    await _seed_state(_fake_redis, state)

    with patch("app.api.oauth.exchange_code", new=AsyncMock(return_value={"access_token": "tok"})), \
         patch("app.api.oauth.get_user_info", new=AsyncMock(side_effect=RuntimeError("userinfo fail"))):
        resp = await client.post("/api/v1/auth/oauth/google/callback", json={
            "code": "code-ok", "state": state,
        })
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "google_userinfo_failed"
