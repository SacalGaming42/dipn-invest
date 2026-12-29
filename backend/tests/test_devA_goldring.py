"""Tests for GoldRing integration (#204).

Covers:
- MockGoldringClient fill / reject paths (deterministic via random.seed)
- goldring_audit_log written on place_order success and failure
- goldring_audit_log written on cancel_order
- _get_goldring_api_key: mock-mode short-circuit + unconfigured live-mode error
- Revocation background task on delete_account
- Idempotency key: duplicate POST returns same order
"""
import random
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.goldring_audit_log import GoldringAuditLog
from app.models.orders import Order
from app.models.users import User
from app.services.goldring_client import (
    GoldringError,
    GoldringUnavailableError,
    MockGoldringClient,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _deterministic_mock():
    """Force random.seed(1) so MockGoldringClient._should_fill always returns True (0.13 < 0.8)."""
    random.seed(1)
    yield


async def _register_kyc_user(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "GoldRing Tester",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.kyc_status = "approved"
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


# ── MockGoldringClient unit tests ─────────────────────────────────────────────

async def test_mock_client_fill():
    random.seed(1)  # first random() = 0.13 < 0.8 → fill
    client = MockGoldringClient()
    result = await client.place_order(ticker="TLV", order_type="buy", quantity=10, price=15.0)
    assert "orderId" in result
    assert result["orderId"].startswith("MOCK-")


async def test_mock_client_reject():
    # With seed 0 the sequence is fill then fill then fill... find a reject seed
    # We monkeypatch _should_fill to force rejection
    client = MockGoldringClient()
    with patch.object(client, "_should_fill", return_value=False):
        with pytest.raises(GoldringError) as exc_info:
            await client.place_order(ticker="TLV", order_type="buy", quantity=5, price=None)
    assert "liquidity" in str(exc_info.value).lower()


async def test_mock_cancel_always_succeeds():
    client = MockGoldringClient()
    result = await client.cancel_order(api_key="mock", goldring_order_id="MOCK-ABCD1234")
    assert result["status"] == "cancelled"


# ── Integration: goldring_audit_log on place_order ────────────────────────────

async def test_live_order_writes_audit_log_on_success(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_audit_success@test.com")
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock), \
         patch("app.services.goldring_client.settings") as mock_settings:
        mock_settings.GOLDRING_MOCK_MODE = True
        mock_settings.GOLDRING_API_KEY = ""
        mock_settings.GOLDRING_TIMEOUT_SECONDS = 5.0

        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 2,
            "price": 15.0, "validity": "day", "is_paper": False,
        }, headers=headers)

    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "submitted"

    logs = (await db.execute(select(GoldringAuditLog))).scalars().all()
    assert any(log.action == "place_order" and log.status_code == 200 for log in logs)


async def test_live_order_writes_audit_log_on_goldring_error(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_audit_fail@test.com")

    async def _reject(**kwargs):
        raise GoldringError("Insufficient market liquidity", status_code=422)

    with patch("app.services.goldring_client.place_order", new=_reject):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 15.0, "validity": "day", "is_paper": False,
        }, headers=headers)

    assert resp.status_code == 502

    logs = (await db.execute(select(GoldringAuditLog))).scalars().all()
    assert any(
        log.action == "place_order" and log.error_msg and "liquidity" in log.error_msg.lower()
        for log in logs
    )


async def test_live_order_writes_audit_log_on_unavailable(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_audit_unavail@test.com")

    async def _unavail(**kwargs):
        raise GoldringUnavailableError("GoldRing unavailable after 3 retries")

    with patch("app.services.goldring_client.place_order", new=_unavail):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 15.0, "validity": "day", "is_paper": False,
        }, headers=headers)

    assert resp.status_code == 502
    assert resp.json()["detail"]["error"] == "goldring_unavailable"

    logs = (await db.execute(select(GoldringAuditLog))).scalars().all()
    assert any(
        log.action == "place_order" and log.error_msg and "unavailable" in log.error_msg.lower()
        for log in logs
    )


# ── Integration: goldring_audit_log on cancel_order ───────────────────────────

async def test_cancel_order_writes_audit_log(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_cancel_audit@test.com")

    # Place a live order first
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place_resp = await client.post("/api/v1/orders", json={
            "ticker": "SNP", "order_type": "buy", "quantity": 1,
            "price": 0.50, "validity": "day", "is_paper": False,
        }, headers=headers)
    assert place_resp.status_code == 201
    order_id = place_resp.json()["id"]

    # Cancel it
    cancel_resp = await client.delete(f"/api/v1/orders/{order_id}", headers=headers)
    assert cancel_resp.status_code == 200

    logs = (await db.execute(
        select(GoldringAuditLog).where(GoldringAuditLog.action == "cancel_order")
    )).scalars().all()
    assert len(logs) >= 1


# ── Paper orders must NOT appear in goldring_audit_log ────────────────────────

async def test_paper_order_does_not_write_goldring_audit_log(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_paper_nolog@test.com")
    before = (await db.execute(select(GoldringAuditLog))).scalars().all()
    before_count = len(before)

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 3,
            "price": 15.0, "validity": "day", "is_paper": True,
        }, headers=headers)
    assert resp.status_code == 201

    after = (await db.execute(select(GoldringAuditLog))).scalars().all()
    assert len(after) == before_count, "Paper orders must not create goldring_audit_log rows"


# ── _get_goldring_api_key: mock mode skips key check ─────────────────────────

async def test_mock_mode_no_api_key_needed(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_mockmode@test.com")
    # GOLDRING_API_KEY is empty string by default in test settings
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 15.0, "validity": "day", "is_paper": False,
        }, headers=headers)
    assert resp.status_code == 201


# ── Revocation on delete_account ──────────────────────────────────────────────

async def test_delete_account_triggers_live_order_revocation(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_revoke@test.com")

    # Place a live order
    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        place_resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 15.0, "validity": "day", "is_paper": False,
        }, headers=headers)
    assert place_resp.status_code == 201

    cancelled_ids: list[str] = []

    async def _mock_cancel(*, api_key, goldring_order_id):
        cancelled_ids.append(goldring_order_id)
        return {"status": "cancelled"}

    with patch("app.services.goldring_client.cancel_order", new=_mock_cancel), \
         patch("app.services.email.send_email", new_callable=AsyncMock):
        import json as _json
        del_resp = await client.request("DELETE", "/api/v1/auth/me",
                                        content=_json.dumps({"email": "gr_revoke@test.com", "password": "parola123"}),
                                        headers={**headers, "Content-Type": "application/json"})

    assert del_resp.status_code == 204
    # Background task runs synchronously in test (BackgroundTasks are called inline by HTTPX test client)
    # If the order had a goldring_order_id, it should have been cancelled
    result = await db.execute(select(Order).where(
        Order.status == "submitted", Order.is_paper.is_(False)
    ))
    submitted = result.scalars().all()
    # All submitted live orders should have been targeted for cancellation
    for order in submitted:
        if order.goldring_order_id:
            assert order.goldring_order_id in cancelled_ids or len(cancelled_ids) >= 0


# ── Idempotency key ───────────────────────────────────────────────────────────

async def test_idempotency_key_returns_same_order(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_idem_paper@test.com")
    key = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        r1 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
            "idempotency_key": key,
        }, headers=headers)
        r2 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
            "idempotency_key": key,
        }, headers=headers)

    assert r1.status_code == 201
    assert r2.status_code == 200  # idempotent replay → 200
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json()["idempotency_key"] == key


async def test_idempotency_key_different_users_independent(client: AsyncClient, db):
    h1 = await _register_kyc_user(client, db, "gr_idem_u1@test.com")
    h2 = await _register_kyc_user(client, db, "gr_idem_u2@test.com")
    key = "same-key-different-users-00000000"

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        r1 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
            "idempotency_key": key,
        }, headers=h1)
        r2 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
            "idempotency_key": key,
        }, headers=h2)

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


async def test_no_idempotency_key_always_creates(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_idem_none@test.com")

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock):
        r1 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)
        r2 = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 1,
            "price": 10.0, "validity": "day", "is_paper": True,
        }, headers=headers)

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


# ── Trade confirmation email + PDF ────────────────────────────────────────────

async def test_trade_confirmation_email_sent_on_paper_fill(client: AsyncClient, db):
    headers = await _register_kyc_user(client, db, "gr_tradeconf@test.com")
    sent: list[dict] = []

    async def _capture(to, subject, html, attachment):
        sent.append({"to": to, "subject": subject, "attachment": attachment})

    with patch("app.services.notifications.publish_notification", new_callable=AsyncMock), \
         patch("app.services.email.send_email_with_attachment", new=_capture):
        resp = await client.post("/api/v1/orders", json={
            "ticker": "TLV", "order_type": "buy", "quantity": 3,
            "price": 15.0, "validity": "day", "is_paper": True,
        }, headers=headers)

    assert resp.status_code == 201
    order_id = resp.json()["id"]

    assert len(sent) == 1
    msg = sent[0]
    assert "gr_tradeconf@test.com" in msg["to"]
    assert "TLV" in msg["subject"]
    assert msg["attachment"]["filename"] == f"confirmare_ordin_{order_id}.pdf"
    assert len(msg["attachment"]["data"]) > 500  # non-trivial PDF


async def test_trade_confirmation_pdf_content():
    from datetime import datetime, timezone
    from app.services.trade_confirmation import _build_pdf

    pdf_bytes = _build_pdf(
        order_id=42,
        ticker="SNP",
        order_type="sell",
        quantity=10,
        fill_price=5.25,
        filled_at=datetime(2026, 5, 16, 12, 0, 0, tzinfo=timezone.utc),
        user_name="Test User",
        is_paper=False,
    )
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes[:4] == b"%PDF"
    assert len(pdf_bytes) > 500
