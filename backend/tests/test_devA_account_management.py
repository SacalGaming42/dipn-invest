"""
Integration tests for #188 — account management endpoints.

Covers:
  - change-password: email-verified gate, wrong current, same password, success
  - forgot-password: no enumeration (204 always), known email 204
  - reset-password: invalid token, already-used token, success
  - change-email: email-verified gate, wrong password, same email, taken email, success
  - sessions: list active, revoke all, revoke single, not-found
  - delete-account: email-verified gate, wrong password, success
  - recover-account: invalid token, success
"""
import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User
from app.models.refresh_tokens import RefreshToken
from app.core.security import create_account_recovery_token
from app.api.account import _issue_reset_token


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register(client: AsyncClient, email: str, **kwargs):
    payload = {
        "email": email,
        "password": "parola123",
        "full_name": "Test User",
        "terms_accepted": True,
    }
    payload.update(kwargs)
    return await client.post("/api/v1/auth/register", json=payload)


async def _verify_db(db, email: str) -> User:
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return user


async def _login(client: AsyncClient, email: str, password: str = "parola123"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["access_token"], data.get("refresh_token")


async def _register_login(client: AsyncClient, db, email: str, **kwargs) -> str:
    await _register(client, email, **kwargs)
    await _verify_db(db, email)
    token, _ = await _login(client, email)
    return token


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ── change-password ───────────────────────────────────────────────────────────

async def test_change_password_requires_email_verified(client: AsyncClient, db):
    """Endpoint returns 403 EMAIL_NOT_VERIFIED when email_verified is False at request time."""
    token = await _register_login(client, db, "cp_unverified@test.com")

    # Revoke email verification after obtaining the token
    result = await db.execute(select(User).where(User.email == "cp_unverified@test.com"))
    user = result.scalar_one()
    user.email_verified = False
    await db.commit()

    resp = await client.post(
        "/api/v1/auth/me/change-password",
        json={"current_password": "parola123", "new_password": "nouaParola1"},
        headers=_auth(token),
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_change_password_wrong_current_returns_401(client: AsyncClient, db):
    """Wrong current_password returns 401 after email is verified."""
    token = await _register_login(client, db, "cp_wrongpw@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-password",
        json={"current_password": "gresita123", "new_password": "nouaParola1"},
        headers=_auth(token),
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_current_password"


async def test_change_password_same_as_current_returns_422(client: AsyncClient, db):
    """new_password identical to current_password returns 422."""
    token = await _register_login(client, db, "cp_same@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-password",
        json={"current_password": "parola123", "new_password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"] == "new_password_same_as_current"


async def test_change_password_success(client: AsyncClient, db):
    """Verified user with correct credentials can change password."""
    token = await _register_login(client, db, "cp_ok@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-password",
        json={"current_password": "parola123", "new_password": "nouaParola1"},
        headers=_auth(token),
    )
    assert resp.status_code == 200
    assert resp.json()["message"] == "password_changed"

    # Old password no longer works
    resp2 = await client.post("/api/v1/auth/login", json={"email": "cp_ok@test.com", "password": "parola123"})
    assert resp2.status_code == 401


# ── forgot-password / reset-password ─────────────────────────────────────────

async def test_forgot_password_unknown_email_returns_204(client: AsyncClient):
    """Unknown email must return 204 — no enumeration."""
    resp = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@noexist.com"})
    assert resp.status_code == 204


async def test_forgot_password_known_email_returns_204(client: AsyncClient, db):
    """Known active email also returns 204 (same status as unknown)."""
    await _register(client, "fp_known@test.com")
    await _verify_db(db, "fp_known@test.com")
    resp = await client.post("/api/v1/auth/forgot-password", json={"email": "fp_known@test.com"})
    assert resp.status_code == 204


async def test_reset_password_invalid_token_returns_400(client: AsyncClient):
    """Garbage token returns 400."""
    resp = await client.post("/api/v1/auth/reset-password", json={"token": "notavalidtoken", "new_password": "NewPass123"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "invalid_reset_token"


async def test_reset_password_success(client: AsyncClient, db, fake_redis):
    """Valid reset token allows password reset; token is then single-use."""
    await _register(client, "rp_ok@test.com")
    user = await _verify_db(db, "rp_ok@test.com")

    token = await _issue_reset_token(user, fake_redis)
    resp = await client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "ResetPass1"})
    assert resp.status_code == 200
    assert resp.json()["message"] == "password_reset"

    # Old password no longer works
    resp2 = await client.post("/api/v1/auth/login", json={"email": "rp_ok@test.com", "password": "parola123"})
    assert resp2.status_code == 401

    # Token is single-use — same token rejected now (consumed via GETDEL)
    resp3 = await client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "AnotherPass1"})
    assert resp3.status_code == 400
    assert resp3.json()["detail"]["error"] == "invalid_reset_token"


# ── change-email ──────────────────────────────────────────────────────────────

async def test_change_email_requires_email_verified(client: AsyncClient, db):
    """Endpoint returns 403 EMAIL_NOT_VERIFIED when email_verified is False at request time."""
    token = await _register_login(client, db, "ce_unverified@test.com")

    result = await db.execute(select(User).where(User.email == "ce_unverified@test.com"))
    user = result.scalar_one()
    user.email_verified = False
    await db.commit()

    resp = await client.post(
        "/api/v1/auth/me/change-email",
        json={"new_email": "new@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_change_email_wrong_password_returns_401(client: AsyncClient, db):
    """Wrong password returns 401."""
    token = await _register_login(client, db, "ce_wrongpw@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-email",
        json={"new_email": "updated@test.com", "password": "gresita123"},
        headers=_auth(token),
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_password"


async def test_change_email_same_as_current_returns_422(client: AsyncClient, db):
    """Requesting the same email returns 422."""
    token = await _register_login(client, db, "ce_same@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-email",
        json={"new_email": "ce_same@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"] == "new_email_same_as_current"


async def test_change_email_taken_returns_409(client: AsyncClient, db):
    """Email already in use by another account returns 409."""
    await _register(client, "ce_taken_owner@test.com")
    token = await _register_login(client, db, "ce_requester@test.com")

    resp = await client.post(
        "/api/v1/auth/me/change-email",
        json={"new_email": "ce_taken_owner@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "email_taken"


async def test_change_email_success(client: AsyncClient, db):
    """Valid request returns 204 and sets pending_email on the user."""
    token = await _register_login(client, db, "ce_ok@test.com")
    resp = await client.post(
        "/api/v1/auth/me/change-email",
        json={"new_email": "ce_ok_new@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 204

    result = await db.execute(select(User).where(User.email == "ce_ok@test.com"))
    user = result.scalar_one()
    assert user.pending_email == "ce_ok_new@test.com"


# ── sessions ──────────────────────────────────────────────────────────────────

async def test_list_sessions_returns_active_tokens(client: AsyncClient, db):
    """GET /me/sessions returns at least the session created at login."""
    token = await _register_login(client, db, "sess_list@test.com")
    resp = await client.get("/api/v1/auth/me/sessions", headers=_auth(token))
    assert resp.status_code == 200
    sessions = resp.json()
    assert isinstance(sessions, list)
    assert len(sessions) >= 1
    assert "id" in sessions[0]
    assert "expires_at" in sessions[0]


async def test_revoke_all_sessions(client: AsyncClient, db):
    """DELETE /me/sessions revokes all tokens and returns a count."""
    token = await _register_login(client, db, "sess_revoke_all@test.com")
    resp = await client.delete("/api/v1/auth/me/sessions", headers=_auth(token))
    assert resp.status_code == 200
    data = resp.json()
    assert data["message"] == "all_sessions_revoked"
    assert data["count"] >= 1

    # Sessions list should now be empty
    resp2 = await client.get("/api/v1/auth/me/sessions", headers=_auth(token))
    assert resp2.json() == []


async def test_revoke_single_session(client: AsyncClient, db):
    """DELETE /me/sessions/{id} revokes only that session."""
    token = await _register_login(client, db, "sess_single@test.com")

    sessions_resp = await client.get("/api/v1/auth/me/sessions", headers=_auth(token))
    session_id = sessions_resp.json()[0]["id"]

    resp = await client.delete(f"/api/v1/auth/me/sessions/{session_id}", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["message"] == "session_revoked"


async def test_revoke_session_not_found(client: AsyncClient, db):
    """Non-existent session_id returns 404."""
    token = await _register_login(client, db, "sess_notfound@test.com")
    resp = await client.delete("/api/v1/auth/me/sessions/999999", headers=_auth(token))
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "session_not_found"


# ── delete-account / recover-account ─────────────────────────────────────────

async def test_delete_account_requires_email_verified(client: AsyncClient, db):
    """Endpoint returns 403 EMAIL_NOT_VERIFIED when email_verified is False at request time."""
    token = await _register_login(client, db, "del_unverified@test.com")

    result = await db.execute(select(User).where(User.email == "del_unverified@test.com"))
    user = result.scalar_one()
    user.email_verified = False
    await db.commit()

    resp = await client.request(
        "DELETE", "/api/v1/auth/me",
        json={"email": "del_unverified@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_delete_account_wrong_password_returns_401(client: AsyncClient, db):
    """Wrong password returns 401 after email is verified."""
    token = await _register_login(client, db, "del_wrongpw@test.com")
    resp = await client.request(
        "DELETE", "/api/v1/auth/me",
        json={"email": "del_wrongpw@test.com", "password": "gresita123"},
        headers=_auth(token),
    )
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_password"


async def test_delete_account_success(client: AsyncClient, db):
    """Verified user with correct password is soft-deleted (is_active=False)."""
    token = await _register_login(client, db, "del_ok@test.com")
    resp = await client.request(
        "DELETE", "/api/v1/auth/me",
        json={"email": "del_ok@test.com", "password": "parola123"},
        headers=_auth(token),
    )
    assert resp.status_code == 204

    result = await db.execute(select(User).where(User.email == "del_ok@test.com"))
    user = result.scalar_one()
    assert user.is_active is False
    assert user.deletion_requested_at is not None


async def test_recover_account_invalid_token(client: AsyncClient):
    """Garbage token returns 400 invalid_recovery_token."""
    resp = await client.post("/api/v1/auth/recover-account", json={"token": "garbagetoken"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "invalid_recovery_token"


async def test_recover_account_success(client: AsyncClient, db):
    """Valid recovery token restores is_active=True and clears deletion_requested_at."""
    token = await _register_login(client, db, "rec_ok@test.com")

    # Soft-delete the account
    await client.request("DELETE", "/api/v1/auth/me", json={"email": "rec_ok@test.com", "password": "parola123"}, headers=_auth(token))

    result = await db.execute(select(User).where(User.email == "rec_ok@test.com"))
    user = result.scalar_one()
    assert user.is_active is False

    recovery_token = create_account_recovery_token(user.id)
    resp = await client.post("/api/v1/auth/recover-account", json={"token": recovery_token})
    assert resp.status_code == 200
    assert resp.json()["message"] == "account_recovered"

    await db.refresh(user)
    assert user.is_active is True
    assert user.deletion_requested_at is None
