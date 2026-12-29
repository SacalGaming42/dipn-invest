"""
Deep integration tests for QA #16 — CNP / vârstă / județ în KYC flow.

Covers:
  - Valid profile accepted (POST /kyc/profile → 201)
  - CNP masked in response (first 6 chars visible, 7 stars)
  - GET /kyc/profile returns same data
  - Second POST updates existing profile (upsert)
  - CNP stored encrypted in DB (not plaintext)
  - Invalid CNP format → 422
  - Invalid CNP checksum → 422
  - Invalid county code → 422
  - Missing fields → 422
  - Unauthenticated POST → 401
  - Unauthenticated GET → 401
  - GET before any profile submitted → 404
  - Non-individual account_type → 422
"""
import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy import select, text

from app.models.kyc_profile import KYCProfile
from app.models.users import User

# Two pre-verified valid CNPs (format + checksum)
VALID_CNP_1 = "1850101221145"   # checksum digit = 5
VALID_CNP_2 = "1901010100019"   # checksum digit = 9


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _register_verify_login(client: AsyncClient, db, email: str) -> str:
    await client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "parola123",
        "full_name": "Test KYC",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _post_profile(client: AsyncClient, token: str, **overrides) -> object:
    payload = {
        "cnp": VALID_CNP_1,
        "birth_date": "1985-01-01",
        "county": "CJ",
        **overrides,
    }
    return await client.post("/api/v1/kyc/profile", json=payload, headers=_auth(token))


# ── Happy path ────────────────────────────────────────────────────────────────

async def test_submit_profile_returns_201(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_happy@test.com")
    resp = await _post_profile(client, token)

    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["county"] == "CJ"
    assert data["birth_date"] == "1985-01-01"
    assert "submitted_at" in data
    assert "updated_at" in data


async def test_cnp_masked_in_response(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_mask@test.com")
    resp = await _post_profile(client, token)

    assert resp.status_code == 201, resp.text
    masked = resp.json()["cnp_masked"]
    # First 6 chars visible, last 7 replaced with *
    assert masked == VALID_CNP_1[:6] + "*" * 7
    assert VALID_CNP_1[6:] not in masked


async def test_get_profile_returns_same_data(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_get@test.com")
    await _post_profile(client, token)

    resp = await client.get("/api/v1/kyc/profile", headers=_auth(token))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["cnp_masked"] == VALID_CNP_1[:6] + "*" * 7
    assert data["county"] == "CJ"
    assert data["birth_date"] == "1985-01-01"


async def test_second_post_updates_profile(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_update@test.com")
    await _post_profile(client, token, cnp=VALID_CNP_1, county="CJ")

    resp = await _post_profile(client, token, cnp=VALID_CNP_2, county="IS")
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["cnp_masked"] == VALID_CNP_2[:6] + "*" * 7
    assert data["county"] == "IS"

    # GET should reflect the new data
    get_resp = await client.get("/api/v1/kyc/profile", headers=_auth(token))
    assert get_resp.json()["county"] == "IS"


# ── DB encryption ─────────────────────────────────────────────────────────────

async def test_cnp_encrypted_in_db(client: AsyncClient, db):
    """CNP must NOT be stored as plaintext in the database."""
    token = await _register_verify_login(client, db, "kyc_enc@test.com")
    await _post_profile(client, token, cnp=VALID_CNP_1)

    result = await db.execute(select(User).where(User.email == "kyc_enc@test.com"))
    user = result.scalar_one()

    # Read raw bytes from DB (bypass TypeDecorator by using text())
    raw = await db.execute(
        text("SELECT cnp FROM kyc_profiles WHERE user_id = :uid"),
        {"uid": user.id},
    )
    raw_cnp = raw.scalar_one()
    # Raw value must not equal the plaintext CNP
    assert raw_cnp != VALID_CNP_1.encode()
    assert VALID_CNP_1 not in str(raw_cnp)


async def test_cnp_decrypted_correctly_via_orm(client: AsyncClient, db):
    """ORM must decrypt the CNP back to the original value."""
    token = await _register_verify_login(client, db, "kyc_dec@test.com")
    await _post_profile(client, token, cnp=VALID_CNP_1)

    result = await db.execute(select(User).where(User.email == "kyc_dec@test.com"))
    user = result.scalar_one()

    profile_result = await db.execute(
        select(KYCProfile).where(KYCProfile.user_id == user.id)
    )
    profile = profile_result.scalar_one()
    assert profile.cnp == VALID_CNP_1


# ── CNP validation ────────────────────────────────────────────────────────────

async def test_invalid_cnp_format_too_short(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_short@test.com")
    resp = await _post_profile(client, token, cnp="123456789012")  # 12 digits
    assert resp.status_code == 422, resp.text


async def test_invalid_cnp_format_starts_with_zero(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_zero@test.com")
    resp = await _post_profile(client, token, cnp="0850101221145")
    assert resp.status_code == 422, resp.text


async def test_invalid_cnp_format_has_letters(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_letters@test.com")
    resp = await _post_profile(client, token, cnp="185010122114A")
    assert resp.status_code == 422, resp.text


async def test_invalid_cnp_checksum(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_cksum@test.com")
    # Last digit changed from 5 → 6
    resp = await _post_profile(client, token, cnp="1850101221146")
    assert resp.status_code == 422, resp.text
    assert "cifra de control" in resp.text


# ── County validation ─────────────────────────────────────────────────────────

async def test_invalid_county_rejected(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_county@test.com")
    resp = await _post_profile(client, token, county="XX")
    assert resp.status_code == 422, resp.text


async def test_lowercase_county_rejected(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_lower@test.com")
    resp = await _post_profile(client, token, county="cj")
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize("county", [
    "AB", "AR", "CJ", "CT", "IS", "TM", "B", "VN",
])
async def test_valid_counties_accepted(client: AsyncClient, db, county: str):
    token = await _register_verify_login(client, db, f"kyc_county_{county.lower()}@test.com")
    resp = await _post_profile(client, token, county=county)
    assert resp.status_code == 201, resp.text
    assert resp.json()["county"] == county


# ── Missing fields ────────────────────────────────────────────────────────────

async def test_missing_cnp_rejected(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_nocnp@test.com")
    resp = await client.post(
        "/api/v1/kyc/profile",
        json={"birth_date": "1985-01-01", "county": "CJ"},
        headers=_auth(token),
    )
    assert resp.status_code == 422, resp.text


async def test_missing_birth_date_rejected(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_nobd@test.com")
    resp = await client.post(
        "/api/v1/kyc/profile",
        json={"cnp": VALID_CNP_1, "county": "CJ"},
        headers=_auth(token),
    )
    assert resp.status_code == 422, resp.text


async def test_missing_county_rejected(client: AsyncClient, db):
    token = await _register_verify_login(client, db, "kyc_nocounty@test.com")
    resp = await client.post(
        "/api/v1/kyc/profile",
        json={"cnp": VALID_CNP_1, "birth_date": "1985-01-01"},
        headers=_auth(token),
    )
    assert resp.status_code == 422, resp.text


# ── Auth guards ───────────────────────────────────────────────────────────────

async def test_post_profile_unauthenticated(client: AsyncClient):
    resp = await client.post(
        "/api/v1/kyc/profile",
        json={"cnp": VALID_CNP_1, "birth_date": "1985-01-01", "county": "CJ"},
    )
    assert resp.status_code in (401, 403), resp.text


async def test_get_profile_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/v1/kyc/profile")
    assert resp.status_code in (401, 403), resp.text


async def test_get_profile_not_found(client: AsyncClient, db):
    """GET before any profile is submitted must return 404."""
    token = await _register_verify_login(client, db, "kyc_notfound@test.com")
    resp = await client.get("/api/v1/kyc/profile", headers=_auth(token))
    assert resp.status_code == 404, resp.text


# ── account_type guard ────────────────────────────────────────────────────────

async def test_non_individual_account_type_rejected(client: AsyncClient, db):
    """Only individuals can submit a KYC profile."""
    token = await _register_verify_login(client, db, "kyc_company@test.com")

    # Force account_type to "company" directly in DB (API blocks registration)
    result = await db.execute(select(User).where(User.email == "kyc_company@test.com"))
    user = result.scalar_one()
    user.account_type = "company"
    await db.commit()

    resp = await _post_profile(client, token)
    assert resp.status_code == 422, resp.text
    assert "individual" in resp.text
