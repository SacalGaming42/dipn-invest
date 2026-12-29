"""Tests for GET /market/companies/{ticker} — issue #27a."""
import pytest
from datetime import datetime, timezone

from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User


async def _register_verify_login(client: AsyncClient, db, email: str) -> str:
    await client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "parola123",
        "full_name": "Test Companies",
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


@pytest.fixture(autouse=True)
def _seed_companies(seed_companies):
    """Every test in this module needs the BET blue-chip company rows seeded
    (and cleaned up afterwards). See conftest.seed_companies."""


async def test_get_company_tlv(client: AsyncClient, db):
    """Happy path: TLV returns all required fields."""
    token = await _register_verify_login(client, db, "co_tlv@test.com")
    resp = await client.get("/api/v1/market/companies/TLV", headers=_auth(token))

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["ticker"] == "TLV"
    assert data["name"] == "Banca Transilvania"
    assert data["sector"] == "Financiar"
    assert data["industry"] == "Banking"
    assert data["founded_year"] == 1993
    assert data["headquarters"] == "Cluj-Napoca"
    assert data["employees"] > 0
    assert len(data["description"]) > 50
    assert data["market_cap"] > 0
    assert data["shares_outstanding"] > 0
    assert data["website"].startswith("https://")
    assert "bvb.ro" in data["bvb_profile_url"]


async def test_get_company_lowercase_ticker(client: AsyncClient, db):
    """Ticker is case-insensitive: 'tlv' resolves to TLV.json."""
    token = await _register_verify_login(client, db, "co_lower@test.com")
    resp = await client.get("/api/v1/market/companies/tlv", headers=_auth(token))

    assert resp.status_code == 200, resp.text
    assert resp.json()["ticker"] == "TLV"


async def test_get_company_not_found(client: AsyncClient, db):
    """Unknown ticker returns 404 with structured error."""
    token = await _register_verify_login(client, db, "co_404@test.com")
    resp = await client.get("/api/v1/market/companies/XXXX", headers=_auth(token))

    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "company_not_found"
    assert resp.json()["detail"]["code"] == "COMPANY_404"


async def test_get_company_unauthenticated(client: AsyncClient):
    """Without JWT returns 401/403."""
    resp = await client.get("/api/v1/market/companies/TLV")
    assert resp.status_code in (401, 403)


@pytest.mark.parametrize("ticker", [
    "TLV", "SNP", "FP", "SNG", "TGN", "BRD", "TEL",
    "EL", "SNN", "DIGI", "ONE", "TRP", "COTE", "AQ", "WINE",
])
async def test_all_tickers_have_company_data(client: AsyncClient, db, ticker):
    """All 15 BVB tickers must have a company JSON file and return 200."""
    token = await _register_verify_login(client, db, f"co_{ticker.lower()}@test.com")
    resp = await client.get(f"/api/v1/market/companies/{ticker}", headers=_auth(token))

    assert resp.status_code == 200, f"Expected 200 for {ticker}, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert data["ticker"] == ticker
    assert data["market_cap"] > 0
    assert data["employees"] > 0
    assert len(data["description"]) > 50


async def test_company_response_schema(client: AsyncClient, db):
    """Response contains all required schema fields."""
    token = await _register_verify_login(client, db, "co_schema@test.com")
    resp = await client.get("/api/v1/market/companies/SNN", headers=_auth(token))

    assert resp.status_code == 200, resp.text
    data = resp.json()
    required_fields = [
        "ticker", "name", "sector", "industry", "founded_year",
        "headquarters", "employees", "description", "market_cap",
        "shares_outstanding", "website", "bvb_profile_url",
    ]
    for field in required_fields:
        assert field in data, f"Missing field: {field}"
