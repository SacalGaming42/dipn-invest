"""Market endpoint tests (#10 / #21 / #27a)."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.users import User

_MOCK_QUOTE = {
    "ticker": "TLV",
    "name": "Banca Transilvania",
    "last_price": 28.5,
    "change_pct": 0.62,
    "volume": 500_000,
    "open": 28.2,
    "high": 28.8,
    "low": 28.1,
    "close": 28.5,
    "source": "mock",
}

_MOCK_CANDLES_30 = [
    {"time": f"2026-03-{d:02d}", "open": 28.0 + d * 0.05, "high": 28.5 + d * 0.05,
     "low": 27.8 + d * 0.05, "close": 28.0 + d * 0.05, "volume": 100_000}
    for d in range(1, 36)
]


async def _setup(client: AsyncClient, db, email: str) -> dict:
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        await client.post("/api/v1/auth/register", json={
            "email": email, "password": "parola123",
            "full_name": "Market User", "terms_accepted": True,
        })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    tokens = resp.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_session_status(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_session@test.com")
    resp = await client.get("/api/v1/market/session-status", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["state"] in ("open", "pre-market", "closed")
    assert "next_open" in data
    assert "next_close" in data


async def test_list_tickers(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_tickers@test.com")
    with patch("app.services.bvb_feed.get_quotes", new_callable=AsyncMock, return_value=[_MOCK_QUOTE]):
        resp = await client.get("/api/v1/market/tickers", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert len(data["items"]) == 1
    assert data["items"][0]["ticker"] == "TLV"


async def test_get_ticker(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_ticker_detail@test.com")
    with (
        patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_MOCK_QUOTE),
        patch("app.services.bvb_feed.get_ohlc", new_callable=AsyncMock, return_value=_MOCK_CANDLES_30),
    ):
        resp = await client.get("/api/v1/market/tickers/TLV", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ticker"] == "TLV"
    assert isinstance(data["candles"], list)
    assert len(data["candles"]) == 35


async def test_get_ticker_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_ticker_404@test.com")
    with patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, side_effect=Exception("not found")):
        resp = await client.get("/api/v1/market/tickers/INVALID", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "ticker_not_found"


async def test_get_ticker_indicators_no_data(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_ind_empty@test.com")
    with patch("app.services.bvb_feed.get_ohlc", new_callable=AsyncMock, return_value=[]):
        resp = await client.get("/api/v1/market/tickers/TLV/indicators", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ticker"] == "TLV"
    assert data["candles_used"] == 0
    assert data["sma_20"] is None
    assert data["rsi_14"] is None
    assert data["macd"] is None


async def test_get_ticker_indicators_with_data(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_ind_data@test.com")
    with patch("app.services.bvb_feed.get_ohlc", new_callable=AsyncMock, return_value=_MOCK_CANDLES_30):
        resp = await client.get("/api/v1/market/tickers/TLV/indicators", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["candles_used"] == 35
    assert data["sma_20"] is not None
    assert data["rsi_14"] is not None
    assert data["macd"] is not None
    assert "histogram" in data["macd"]


async def test_get_ticker_risk_no_data(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_risk_empty@test.com")
    with (
        patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_MOCK_QUOTE),
        patch("app.services.bvb_feed.get_ohlc", new_callable=AsyncMock, return_value=[]),
    ):
        resp = await client.get("/api/v1/market/tickers/TLV/risk", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ticker"] == "TLV"
    assert data["volatility_annual_pct"] is None
    assert data["risk_score"] == "necunoscut"


async def test_get_ticker_risk_with_data(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_risk_data@test.com")
    with (
        patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, return_value=_MOCK_QUOTE),
        patch("app.services.bvb_feed.get_ohlc", new_callable=AsyncMock, return_value=_MOCK_CANDLES_30),
    ):
        resp = await client.get("/api/v1/market/tickers/TLV/risk", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["volatility_annual_pct"] is not None
    assert data["risk_score"] in ("scăzut", "mediu", "ridicat")
    assert data["beta"] is not None
    assert data["max_drawdown_pct"] is not None


async def test_get_ticker_risk_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_risk_404@test.com")
    with patch("app.services.bvb_feed.get_quote", new_callable=AsyncMock, side_effect=Exception("not found")):
        resp = await client.get("/api/v1/market/tickers/INVALID/risk", headers=headers)
    assert resp.status_code == 404


async def test_list_indices(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_indices@test.com")
    resp = await client.get("/api/v1/market/indices", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    symbols = [i["symbol"] for i in data["items"]]
    assert "BET" in symbols


async def test_top_movers_up(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_movers_up@test.com")
    quotes = [
        {**_MOCK_QUOTE, "ticker": "TLV", "change_pct": 2.5},
        {**_MOCK_QUOTE, "ticker": "SNP", "change_pct": -1.0},
        {**_MOCK_QUOTE, "ticker": "FP", "change_pct": 1.0},
    ]
    with patch("app.services.bvb_feed.get_quotes", new_callable=AsyncMock, return_value=quotes):
        resp = await client.get("/api/v1/market/movers?direction=up&limit=2", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["direction"] == "up"
    assert len(data["items"]) == 2
    assert data["items"][0]["change_pct"] >= data["items"][1]["change_pct"]


async def test_top_movers_down(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_movers_down@test.com")
    quotes = [
        {**_MOCK_QUOTE, "ticker": "TLV", "change_pct": 2.5},
        {**_MOCK_QUOTE, "ticker": "SNP", "change_pct": -1.0},
    ]
    with patch("app.services.bvb_feed.get_quotes", new_callable=AsyncMock, return_value=quotes):
        resp = await client.get("/api/v1/market/movers?direction=down&limit=5", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["direction"] == "down"


async def test_get_company(client: AsyncClient, db, seed_companies):
    headers = await _setup(client, db, "mkt_company@test.com")
    resp = await client.get("/api/v1/market/companies/BRD", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ticker"] == "BRD"
    assert "name" in data


async def test_get_company_not_found(client: AsyncClient, db):
    headers = await _setup(client, db, "mkt_company_404@test.com")
    resp = await client.get("/api/v1/market/companies/NONEXISTENT", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "company_not_found"
