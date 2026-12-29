"""Integration tests for account management endpoints (account.py)."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User
from app.core.security import create_email_verify_token, _create_token


async def _setup(client: AsyncClient, db, email: str, password: str = "parola123") -> tuple[dict, int]:
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        await client.post("/api/v1/auth/register", json={
            "email": email, "password": password,
            "full_name": "Account User", "terms_accepted": True,
        })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    tokens = resp.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    return headers, user.id


# ── Profile ───────────────────────────────────────────────────────────────────

async def test_update_profile(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_patch@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"full_name": "New Name"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "New Name"


async def test_update_profile_language(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_lang@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"language": "ro", "dark_mode": True}, headers=headers)
    assert resp.status_code == 200


# ── Change password ────────────────────────────────────────────────────────────

async def test_change_password_success(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_chpw@test.com")
    resp = await client.post("/api/v1/auth/me/change-password", json={
        "current_password": "parola123", "new_password": "NewParola456",
    }, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["message"] == "password_changed"


async def test_change_password_wrong_current(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_chpw_wrong@test.com")
    resp = await client.post("/api/v1/auth/me/change-password", json={
        "current_password": "WrongPassword1", "new_password": "NewParola456",
    }, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_current_password"


async def test_change_password_same_as_current(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_chpw_same@test.com")
    resp = await client.post("/api/v1/auth/me/change-password", json={
        "current_password": "parola123", "new_password": "parola123",
    }, headers=headers)
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"] == "new_password_same_as_current"


# ── Sessions ──────────────────────────────────────────────────────────────────

async def test_list_sessions(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_sess@test.com")
    resp = await client.get("/api/v1/auth/me/sessions", headers=headers)
    assert resp.status_code == 200
    sessions = resp.json()
    assert isinstance(sessions, list)
    assert len(sessions) >= 1


async def test_revoke_all_sessions(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_revall@test.com")
    resp = await client.delete("/api/v1/auth/me/sessions", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["message"] == "all_sessions_revoked"
    assert data["count"] >= 1


async def test_revoke_session_by_id(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_revid@test.com")
    sessions = (await client.get("/api/v1/auth/me/sessions", headers=headers)).json()
    assert len(sessions) >= 1
    session_id = sessions[0]["id"]

    resp = await client.delete(f"/api/v1/auth/me/sessions/{session_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["message"] == "session_revoked"


async def test_revoke_session_not_found(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_rev404@test.com")
    resp = await client.delete("/api/v1/auth/me/sessions/99999", headers=headers)
    assert resp.status_code == 404


# ── Forgot / reset password ────────────────────────────────────────────────────

async def test_forgot_password_always_204(client: AsyncClient, db):
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        resp = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert resp.status_code == 204


async def test_forgot_password_existing_user(client: AsyncClient, db):
    _, _ = await _setup(client, db, "acct_forgot@test.com")
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        resp = await client.post("/api/v1/auth/forgot-password", json={"email": "acct_forgot@test.com"})
    assert resp.status_code == 204


async def test_reset_password_invalid_token(client: AsyncClient):
    resp = await client.post("/api/v1/auth/reset-password", json={
        "token": "not.a.real.jwt.token", "new_password": "NewPass456!",
    })
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "invalid_reset_token"


# ── Login error paths ──────────────────────────────────────────────────────────

async def test_login_wrong_password(client: AsyncClient, db):
    _, _ = await _setup(client, db, "acct_wrongpw@test.com")
    resp = await client.post("/api/v1/auth/login", json={
        "email": "acct_wrongpw@test.com", "password": "WrongPassword1",
    })
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_credentials"


async def test_login_inactive_user(client: AsyncClient, db):
    headers, user_id = await _setup(client, db, "acct_inactive@test.com")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one()
    user.is_active = False
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={
        "email": "acct_inactive@test.com", "password": "parola123",
    })
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "account_disabled"


# ── Verify email ───────────────────────────────────────────────────────────────

async def test_verify_email_invalid_token(client: AsyncClient):
    resp = await client.post("/api/v1/auth/verify-email", json={"token": "bad.token.here"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "invalid_verification_token"


async def test_verify_email_already_verified(client: AsyncClient, db):
    headers, user_id = await _setup(client, db, "acct_verified@test.com")
    token = create_email_verify_token(user_id)
    resp = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200
    assert resp.json()["message"] == "email_already_verified"


# ── Delete account ─────────────────────────────────────────────────────────────

async def test_delete_account_wrong_password(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_del_wrong@test.com")
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        resp = await client.request(
            "DELETE", "/api/v1/auth/me",
            content=json.dumps({"email": "acct_del_wrong@test.com", "password": "WrongPass1"}),
            headers={**headers, "Content-Type": "application/json"},
        )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_password"


async def test_delete_account_success(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_del_ok@test.com")
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        resp = await client.request(
            "DELETE", "/api/v1/auth/me",
            content=json.dumps({"email": "acct_del_ok@test.com", "password": "parola123"}),
            headers={**headers, "Content-Type": "application/json"},
        )
    assert resp.status_code == 204


# ── News endpoint ──────────────────────────────────────────────────────────────

async def test_list_news_empty(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_news@test.com")
    resp = await client.get("/api/v1/news", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_list_news_with_ticker_filter(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "acct_newstlv@test.com")
    resp = await client.get("/api/v1/news?ticker=TLV", headers=headers)
    assert resp.status_code == 200
    assert isinstance(resp.json()["items"], list)
