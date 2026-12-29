"""MFA endpoint tests (setup / verify / disable)."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pyotp
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _setup(client: AsyncClient, db, email: str) -> tuple[dict, int]:
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        await client.post("/api/v1/auth/register", json={
            "email": email, "password": "parola123",
            "full_name": "MFA User", "terms_accepted": True,
        })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}, user.id


async def test_mfa_setup(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "mfa_setup@test.com")
    resp = await client.post("/api/v1/mfa/setup", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "secret" in data
    assert "otpauth_uri" in data
    assert "DIPN" in data["otpauth_uri"]


async def test_mfa_setup_already_enabled(client: AsyncClient, db):
    headers, user_id = await _setup(client, db, "mfa_setup_dup@test.com")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one()
    user.mfa_enabled = True
    user.mfa_secret = pyotp.random_base32()
    await db.commit()

    resp = await client.post("/api/v1/mfa/setup", headers=headers)
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "mfa_already_enabled"


async def test_mfa_verify_success(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "mfa_verify_ok@test.com")

    setup_resp = await client.post("/api/v1/mfa/setup", headers=headers)
    secret = setup_resp.json()["secret"]

    totp_code = pyotp.TOTP(secret).now()
    resp = await client.post("/api/v1/mfa/verify", json={"totp_code": totp_code}, headers=headers)
    assert resp.status_code == 200
    assert "activat" in resp.json()["message"]


async def test_mfa_verify_wrong_code(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "mfa_verify_bad@test.com")
    await client.post("/api/v1/mfa/setup", headers=headers)

    resp = await client.post("/api/v1/mfa/verify", json={"totp_code": "000000"}, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_totp"


async def test_mfa_verify_no_secret(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "mfa_verify_nosecret@test.com")
    resp = await client.post("/api/v1/mfa/verify", json={"totp_code": "123456"}, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "mfa_setup_required"


async def test_mfa_disable_success(client: AsyncClient, db):
    headers, user_id = await _setup(client, db, "mfa_disable_ok@test.com")

    setup_resp = await client.post("/api/v1/mfa/setup", headers=headers)
    secret = setup_resp.json()["secret"]
    totp = pyotp.TOTP(secret)
    await client.post("/api/v1/mfa/verify", json={"totp_code": totp.now()}, headers=headers)

    resp = await client.post("/api/v1/mfa/disable", json={
        "password": "parola123",
        "totp_code": totp.now(),
    }, headers=headers)
    assert resp.status_code == 200
    assert "dezactivat" in resp.json()["message"]


async def test_mfa_disable_not_enabled(client: AsyncClient, db):
    headers, _ = await _setup(client, db, "mfa_disable_not@test.com")
    resp = await client.post("/api/v1/mfa/disable", json={
        "password": "parola123",
        "totp_code": "123456",
    }, headers=headers)
    assert resp.status_code == 409
    assert resp.json()["detail"]["error"] == "mfa_not_enabled"


async def test_mfa_disable_wrong_password(client: AsyncClient, db):
    headers, user_id = await _setup(client, db, "mfa_disable_wpw@test.com")

    setup_resp = await client.post("/api/v1/mfa/setup", headers=headers)
    secret = setup_resp.json()["secret"]
    totp = pyotp.TOTP(secret)
    await client.post("/api/v1/mfa/verify", json={"totp_code": totp.now()}, headers=headers)

    resp = await client.post("/api/v1/mfa/disable", json={
        "password": "WrongPass1",
        "totp_code": totp.now(),
    }, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "invalid_credentials"
