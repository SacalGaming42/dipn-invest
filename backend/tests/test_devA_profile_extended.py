"""Tests for extended profile fields — issue #264.

Covers:
- PATCH /auth/me with phone, birth_date, gender
- Validation: invalid phone, underage birth_date, wrong gender value
- Partial updates don't wipe existing values
- GET /auth/me returns new fields in UserResponse
- POST /auth/me/photo: success (JPEG/PNG), unsupported type (415), file too large (413)
"""
import io
from datetime import date, datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register_and_login(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Profile Tester",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _tiny_jpeg() -> bytes:
    """Minimal valid JPEG bytes (FFD8 ... FFD9)."""
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\x1e\xc2\x00"
        b"\x08\x08\x08\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01\x01"
        b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00"
        b"\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08"
        b"\t\n\x0b\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
        b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xf5\xf5\xff\xd9"
    )


# ── PATCH /auth/me — extended fields ─────────────────────────────────────────

async def test_patch_phone_success(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_phone@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"phone": "+40740123456"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["phone"] == "+40740123456"


async def test_patch_birth_date_success(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_dob@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"birth_date": "1995-06-15"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["birth_date"] == "1995-06-15"


async def test_patch_gender_success(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_gender@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"gender": "male"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["gender"] == "male"


async def test_patch_all_extended_fields(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_allext@test.com")
    resp = await client.patch("/api/v1/auth/me", json={
        "phone": "0740999888",
        "birth_date": "1990-01-20",
        "gender": "female",
    }, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "0740999888"
    assert data["birth_date"] == "1990-01-20"
    assert data["gender"] == "female"


# ── Validation errors ─────────────────────────────────────────────────────────

async def test_patch_invalid_phone_rejected(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_badphone@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"phone": "not-a-phone"}, headers=headers)
    assert resp.status_code == 422


async def test_patch_underage_rejected(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_underage@test.com")
    today = date.today()
    young = date(today.year - 10, today.month, today.day).isoformat()
    resp = await client.patch("/api/v1/auth/me", json={"birth_date": young}, headers=headers)
    assert resp.status_code == 422


async def test_patch_invalid_gender_rejected(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_badgender@test.com")
    resp = await client.patch("/api/v1/auth/me", json={"gender": "attack_helicopter"}, headers=headers)
    assert resp.status_code == 422


# ── Partial updates don't wipe existing values ────────────────────────────────

async def test_patch_partial_preserves_other_fields(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_partial@test.com")
    # Set phone first
    await client.patch("/api/v1/auth/me", json={"phone": "+40720000001"}, headers=headers)
    # Now update only gender — phone must be preserved
    resp = await client.patch("/api/v1/auth/me", json={"gender": "other"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "+40720000001"
    assert data["gender"] == "other"


# ── GET /auth/me returns new fields ──────────────────────────────────────────

async def test_get_me_returns_extended_fields(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_getme@test.com")
    await client.patch("/api/v1/auth/me", json={
        "phone": "+40745000000", "birth_date": "1988-03-10", "gender": "male",
    }, headers=headers)
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    data = me.json()
    assert data["phone"] == "+40745000000"
    assert data["birth_date"] == "1988-03-10"
    assert data["gender"] == "male"
    assert data["profile_photo_url"] is None  # not set yet


# ── POST /auth/me/photo ───────────────────────────────────────────────────────

async def test_upload_jpeg_photo_success(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_photo_ok@test.com")
    resp = await client.post(
        "/api/v1/auth/me/photo",
        files={"file": ("avatar.jpg", io.BytesIO(_tiny_jpeg()), "image/jpeg")},
        headers=headers,
    )
    assert resp.status_code == 200
    url = resp.json()["profile_photo_url"]
    assert url is not None
    assert url.startswith("/uploads/profiles/")
    assert url.endswith(".jpg")


async def test_upload_png_photo_success(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_photo_png@test.com")
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64  # minimal PNG header
    resp = await client.post(
        "/api/v1/auth/me/photo",
        files={"file": ("avatar.png", io.BytesIO(png_bytes), "image/png")},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["profile_photo_url"].endswith(".png")


async def test_upload_photo_unsupported_type(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_photo_bad@test.com")
    resp = await client.post(
        "/api/v1/auth/me/photo",
        files={"file": ("doc.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")},
        headers=headers,
    )
    assert resp.status_code == 415


async def test_upload_photo_too_large(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_photo_big@test.com")
    big = b"\xff\xd8" + b"\x00" * (5 * 1024 * 1024 + 1)  # 5MB + 1 byte
    resp = await client.post(
        "/api/v1/auth/me/photo",
        files={"file": ("big.jpg", io.BytesIO(big), "image/jpeg")},
        headers=headers,
    )
    assert resp.status_code == 413


async def test_upload_photo_unauthenticated(client: AsyncClient, db):
    resp = await client.post(
        "/api/v1/auth/me/photo",
        files={"file": ("x.jpg", io.BytesIO(_tiny_jpeg()), "image/jpeg")},
    )
    # HTTPBearer returns 403 when no credentials are supplied (401 is only for
    # a present-but-invalid token), matching the convention used elsewhere.
    assert resp.status_code in (401, 403)


# ── Existing PATCH fields still work ─────────────────────────────────────────

async def test_existing_patch_fields_unaffected(client: AsyncClient, db):
    headers = await _register_and_login(client, db, "profile_compat@test.com")
    resp = await client.patch("/api/v1/auth/me", json={
        "full_name": "Test Compat", "language": "en", "dark_mode": True,
    }, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["full_name"] == "Test Compat"
    assert data["language"] == "en"
    assert data["dark_mode"] is True
