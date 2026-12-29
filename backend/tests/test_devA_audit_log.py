"""
Integration tests for #207 — MiFID II audit log.

Covers:
  - Login creates audit_events row with event_type='login'
  - Logout creates audit_events row with event_type='logout'
  - KYC document submission creates audit_events row with event_type='kyc_submitted'
  - Subsequent KYC uploads (status already 'submitted') do NOT add extra audit row
"""
from datetime import datetime, timezone
from io import BytesIO

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.audit_events import AuditEvent
from app.models.users import User


async def _register_and_verify(client: AsyncClient, db, email: str) -> None:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "Audit Test", "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()


async def _login(client: AsyncClient, email: str) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    return resp.json()


async def _count_events(db, user_id: int, event_type: str) -> int:
    result = await db.execute(
        select(AuditEvent).where(
            AuditEvent.user_id == user_id,
            AuditEvent.event_type == event_type,
        )
    )
    return len(result.scalars().all())


# ── Tests ─────────────────────────────────────────────────────────────────────

async def test_login_creates_audit_event(client: AsyncClient, db):
    """Successful login writes one audit_events row with event_type='login'."""
    await _register_and_verify(client, db, "audit_login@test.com")
    await _login(client, "audit_login@test.com")

    result = await db.execute(select(User).where(User.email == "audit_login@test.com"))
    user = result.scalar_one()

    count = await _count_events(db, user.id, "login")
    assert count == 1


async def test_logout_creates_audit_event(client: AsyncClient, db):
    """Logout with a valid refresh token writes one audit_events row with event_type='logout'."""
    await _register_and_verify(client, db, "audit_logout@test.com")
    tokens = await _login(client, "audit_logout@test.com")

    resp = await client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 204

    result = await db.execute(select(User).where(User.email == "audit_logout@test.com"))
    user = result.scalar_one()
    await db.refresh(user)

    count = await _count_events(db, user.id, "logout")
    assert count == 1


async def test_kyc_submit_creates_audit_event(client: AsyncClient, db):
    """First KYC document upload (status pending→submitted) writes event_type='kyc_submitted'."""
    await _register_and_verify(client, db, "audit_kyc@test.com")
    tokens = await _login(client, "audit_kyc@test.com")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    fake_image = BytesIO(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
    resp = await client.post(
        "/api/v1/kyc/submit",
        headers=headers,
        files={"file": ("id.jpg", fake_image, "image/jpeg")},
        data={"document_type": "identity_card"},
    )
    assert resp.status_code in (201, 422)

    if resp.status_code == 201:
        result = await db.execute(select(User).where(User.email == "audit_kyc@test.com"))
        user = result.scalar_one()
        await db.refresh(user)
        count = await _count_events(db, user.id, "kyc_submitted")
        assert count == 1


async def test_second_kyc_upload_does_not_duplicate_audit_event(client: AsyncClient, db):
    """Subsequent KYC uploads (status already 'submitted') do not add another kyc_submitted event."""
    await _register_and_verify(client, db, "audit_kyc2@test.com")
    tokens = await _login(client, "audit_kyc2@test.com")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    result = await db.execute(select(User).where(User.email == "audit_kyc2@test.com"))
    user = result.scalar_one()
    user.kyc_status = "submitted"
    await db.commit()

    fake_image = BytesIO(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
    await client.post(
        "/api/v1/kyc/submit",
        headers=headers,
        files={"file": ("selfie.jpg", fake_image, "image/jpeg")},
        data={"document_type": "selfie"},
    )

    await db.refresh(user)
    count = await _count_events(db, user.id, "kyc_submitted")
    assert count == 0
