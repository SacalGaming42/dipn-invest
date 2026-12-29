"""
Deep integration tests for QA #15 — account_type field at register.

Covers:
  - Default value when omitted
  - "individual" accepted (the only currently-allowed value)
  - "company" and "agency" rejected at API level with 422 (scope decision
    2026-05-12: schema enum keeps all 3 values for future use, but the
    Pydantic validator hard-rejects company + agency at the boundary)
  - Invalid value → 422
  - Persisted correctly in DB
  - Exposed in UserResponse (GET /auth/me)
  - Cannot be changed by re-registering with same email (409 guard still works)
  - Short password still rejected (existing validator unaffected)
  - Missing full_name still rejected (existing validator unaffected)
  - Missing terms_accepted still rejected (existing validator unaffected)
"""
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from datetime import datetime, timezone

from app.models.users import User


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register(client: AsyncClient, email: str, **kwargs) -> object:
    payload = {
        "email": email,
        "password": "parola123",
        "full_name": "Test User",
        "terms_accepted": True,
    }
    payload.update(kwargs)
    return await client.post("/api/v1/auth/register", json=payload)


async def _verify_and_login(client: AsyncClient, db, email: str) -> str:
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


# ── #15: account_type default ─────────────────────────────────────────────────

async def test_register_without_account_type_defaults_to_individual(client: AsyncClient):
    """Omitting account_type defaults to 'individual' and returns 201."""
    resp = await _register(client, "at_default@test.com")
    assert resp.status_code == 201, resp.text
    assert resp.json()["account_type"] == "individual"


# ── #15: only "individual" currently allowed ──────────────────────────────────

async def test_register_individual_accepted(client: AsyncClient):
    """'individual' is the only account_type currently allowed."""
    resp = await _register(client, "at_individual@test.com", account_type="individual")
    assert resp.status_code == 201, resp.text
    assert resp.json()["account_type"] == "individual"


@pytest.mark.parametrize("paused_type", ["company", "agency"])
async def test_register_paused_account_types_rejected(client: AsyncClient, paused_type: str):
    """company + agency are reserved in the enum but rejected at API boundary
    until those flows ship (scope decision 2026-05-12)."""
    resp = await _register(client, f"at_{paused_type}@test.com", account_type=paused_type)
    assert resp.status_code == 422, resp.text
    # Romanian error message is part of the contract — UI surfaces it
    assert "curs de implementare" in resp.text


# ── #15: invalid value ────────────────────────────────────────────────────────

async def test_register_invalid_account_type_rejected(client: AsyncClient):
    """An unknown account_type value must return 422."""
    resp = await _register(client, "at_bad@test.com", account_type="freelancer")
    assert resp.status_code == 422, resp.text


async def test_register_numeric_account_type_rejected(client: AsyncClient):
    """A numeric account_type must return 422."""
    resp = await _register(client, "at_num@test.com", account_type=42)
    assert resp.status_code == 422, resp.text


# ── #15: persisted in DB ──────────────────────────────────────────────────────

async def test_account_type_persisted_in_db(client: AsyncClient, db):
    """account_type must be stored on the User row in the DB."""
    resp = await _register(client, "at_db@test.com", account_type="individual")
    assert resp.status_code == 201, resp.text

    result = await db.execute(select(User).where(User.email == "at_db@test.com"))
    user = result.scalar_one()
    assert user.account_type == "individual"


# ── #15: exposed in GET /auth/me ─────────────────────────────────────────────

async def test_me_exposes_account_type(client: AsyncClient, db):
    """GET /auth/me must include account_type in the response."""
    await _register(client, "at_me@test.com", account_type="individual")
    token = await _verify_and_login(client, db, "at_me@test.com")

    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["account_type"] == "individual"


# ── Regression: existing validators still work ────────────────────────────────

async def test_short_password_still_rejected(client: AsyncClient):
    """Existing password-strength validator must still fire with account_type present."""
    resp = await _register(client, "at_shortpw@test.com", password="abc", account_type="individual")
    assert resp.status_code == 422, resp.text


async def test_missing_full_name_rejected(client: AsyncClient):
    """full_name is required — must still be enforced."""
    resp = await client.post("/api/v1/auth/register", json={
        "email": "at_noname@test.com",
        "password": "parola123",
        "account_type": "individual",
        "terms_accepted": True,
    })
    assert resp.status_code == 422, resp.text


async def test_terms_not_accepted_rejected(client: AsyncClient):
    """terms_accepted=False must still return 422 even with account_type present."""
    resp = await _register(client, "at_noterms@test.com", account_type="individual", terms_accepted=False)
    assert resp.status_code == 422, resp.text


async def test_terms_missing_rejected(client: AsyncClient):
    """Omitting terms_accepted entirely must still return 422."""
    resp = await client.post("/api/v1/auth/register", json={
        "email": "at_noterms2@test.com",
        "password": "parola123",
        "full_name": "Test User",
        "account_type": "individual",
    })
    assert resp.status_code == 422, resp.text


async def test_duplicate_email_still_rejected(client: AsyncClient):
    """409 on duplicate email must still fire regardless of account_type."""
    await _register(client, "at_dup@test.com", account_type="individual")
    resp = await _register(client, "at_dup@test.com", account_type="individual")
    assert resp.status_code == 409, resp.text


# ── Account type in register response ────────────────────────────────────────

async def test_register_response_contains_account_type(client: AsyncClient):
    """The 201 response body must include account_type (part of UserResponse)."""
    resp = await _register(client, "at_resp@test.com", account_type="individual")
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert "account_type" in data
    assert data["account_type"] == "individual"
