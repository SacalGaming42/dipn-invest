"""
Integration tests for the auto-KYC flow:
  - POST /kyc/submit triggers auto-review once both identity_card + selfie exist
  - run_auto_review_for_user persists scores and flips kyc_status
  - POST /kyc/admin/auto-review/{user_id} re-runs on demand

We mock the actual auto_review() pipeline so tests don't depend on the
tesseract binary. The DB orchestration is still exercised end-to-end.
"""
import io
import pytest
import pytest_asyncio
from datetime import datetime, timezone

from httpx import AsyncClient
from sqlalchemy import select
from unittest.mock import patch

from app.models.kyc_documents import KYCDocument
from app.models.users import User
from app.services.kyc_verification import AutoReviewResult

VALID_CNP = "1850101221145"


# ── Helpers (mirror those in test_devA_kyc_profile so each test file is self-contained) ──


async def _register_verify_login(client: AsyncClient, db, email: str) -> tuple[str, int]:
    await client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "parola123",
        "full_name": "Auto KYC",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()

    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"], user.id


async def _post_profile(client: AsyncClient, token: str):
    return await client.post(
        "/api/v1/kyc/profile",
        json={"cnp": VALID_CNP, "birth_date": "1985-01-01", "county": "CJ"},
        headers={"Authorization": f"Bearer {token}"},
    )


# ~200 bytes of garbage — passes the StubFaceMatcher's "is this an image?" length check
# and avoids needing a real PNG since OCR is mocked anyway.
DUMMY_FILE = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


async def _upload(client: AsyncClient, token: str, doc_type: str):
    return await client.post(
        "/api/v1/kyc/submit",
        files={"file": ("doc.png", io.BytesIO(DUMMY_FILE), "image/png")},
        data={"document_type": doc_type},
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest_asyncio.fixture
async def stub_api_trigger():
    """Stops the /kyc/submit endpoint's BackgroundTasks from hitting real MySQL.
    Tests that want to verify the trigger fires patch over this themselves.
    Tests that only care about the orchestration call run_auto_review_for_user
    directly with TestSessionLocal.
    """
    with patch("app.api.kyc.run_auto_review_for_user") as mock:
        yield mock


# ── Tests ─────────────────────────────────────────────────────────────────────


async def test_auto_review_not_triggered_until_both_docs(client: AsyncClient, db):
    """First upload (ID only) must not flip status to approved/rejected."""
    token, user_id = await _register_verify_login(client, db, "auto_one@example.com")
    await _post_profile(client, token)

    with patch("app.api.kyc.run_auto_review_for_user") as mock_run:
        resp = await _upload(client, token, "identity_card")
        assert resp.status_code == 201, resp.text
        mock_run.assert_not_called()


async def test_auto_review_triggered_after_both_docs(client: AsyncClient, db):
    """Second upload (now ID + selfie present) must enqueue the background task."""
    token, user_id = await _register_verify_login(client, db, "auto_both@example.com")
    await _post_profile(client, token)

    with patch("app.api.kyc.run_auto_review_for_user") as mock_run:
        await _upload(client, token, "identity_card")
        await _upload(client, token, "selfie")
        # BackgroundTasks fires after response within the request lifespan,
        # so by the time the await returns, the task has been awaited.
        mock_run.assert_called_with(user_id)


async def test_run_auto_review_persists_approved(client: AsyncClient, db, stub_api_trigger, session_factory):
    """Direct call: simulate approved decision, check DB columns + status flip."""
    from app.services import kyc_verification

    token, user_id = await _register_verify_login(client, db, "auto_approved@example.com")
    await _post_profile(client, token)
    await _upload(client, token, "identity_card")
    await _upload(client, token, "selfie")

    fake = AutoReviewResult(
        decision="approved", reason=None,
        cnp_score=1.0, face_score=0.95,
        details={"ocr_sample": "CNP 1850101221145"},
    )
    with patch.object(kyc_verification, "auto_review", return_value=fake):
        result = await kyc_verification.run_auto_review_for_user(user_id, session_factory=session_factory)

    assert result is not None and result.decision == "approved"
    refreshed = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    await db.refresh(refreshed)
    assert refreshed.kyc_status == "approved"
    assert refreshed.kyc_auto_review_decision == "approved"
    assert refreshed.kyc_auto_review_cnp_score == 1.0
    assert refreshed.kyc_auto_review_face_score == 0.95
    assert refreshed.kyc_reviewed_at is not None


async def test_run_auto_review_persists_rejected(client: AsyncClient, db, stub_api_trigger, session_factory):
    from app.services import kyc_verification

    token, user_id = await _register_verify_login(client, db, "auto_rejected@example.com")
    await _post_profile(client, token)
    await _upload(client, token, "identity_card")
    await _upload(client, token, "selfie")

    fake = AutoReviewResult(
        decision="rejected", reason="CNP nu corespunde",
        cnp_score=0.0, face_score=0.9,
        details={},
    )
    with patch.object(kyc_verification, "auto_review", return_value=fake):
        await kyc_verification.run_auto_review_for_user(user_id, session_factory=session_factory)

    refreshed = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    await db.refresh(refreshed)
    assert refreshed.kyc_status == "rejected"
    assert refreshed.kyc_rejection_reason == "CNP nu corespunde"


async def test_run_auto_review_needs_review_keeps_submitted(client: AsyncClient, db, stub_api_trigger, session_factory):
    """needs_review must NOT flip kyc_status — leaves it for admin queue."""
    from app.services import kyc_verification

    token, user_id = await _register_verify_login(client, db, "auto_needs@example.com")
    await _post_profile(client, token)
    await _upload(client, token, "identity_card")
    await _upload(client, token, "selfie")

    # Status should already be "submitted" from the upload
    pre = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    await db.refresh(pre)
    assert pre.kyc_status == "submitted"

    fake = AutoReviewResult(
        decision="needs_review", reason=None,
        cnp_score=0.5, face_score=0.9,
        details={},
    )
    with patch.object(kyc_verification, "auto_review", return_value=fake):
        await kyc_verification.run_auto_review_for_user(user_id, session_factory=session_factory)

    refreshed = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    await db.refresh(refreshed)
    assert refreshed.kyc_status == "submitted", "needs_review must not auto-flip status"
    assert refreshed.kyc_auto_review_decision == "needs_review"


async def test_run_auto_review_skips_without_profile(client: AsyncClient, db, stub_api_trigger, session_factory):
    """User uploaded docs but never filled the profile — can't verify CNP."""
    token, user_id = await _register_verify_login(client, db, "auto_noprofile@example.com")
    await _upload(client, token, "identity_card")
    await _upload(client, token, "selfie")

    from app.services import kyc_verification
    result = await kyc_verification.run_auto_review_for_user(user_id, session_factory=session_factory)
    assert result is None


async def test_run_auto_review_skips_when_already_approved(client: AsyncClient, db, session_factory):
    """Once approved, re-running the pipeline must be a no-op."""
    from app.services import kyc_verification

    token, user_id = await _register_verify_login(client, db, "auto_alreadyok@example.com")
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    user.kyc_status = "approved"
    await db.commit()

    result = await kyc_verification.run_auto_review_for_user(user_id, session_factory=session_factory)
    assert result is None


async def test_admin_auto_review_endpoint_requires_admin(client: AsyncClient, db):
    token, _ = await _register_verify_login(client, db, "auto_notadmin@example.com")
    resp = await client.post(
        "/api/v1/kyc/admin/auto-review/1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


async def test_admin_auto_review_returns_result(client: AsyncClient, db, stub_api_trigger, session_factory):
    """Admin manually triggers auto-review and gets the decision back."""
    from unittest.mock import AsyncMock

    user_token, user_id = await _register_verify_login(client, db, "auto_target@example.com")
    await _post_profile(client, user_token)
    await _upload(client, user_token, "identity_card")
    await _upload(client, user_token, "selfie")

    # Make a second user with admin role
    admin_token, admin_id = await _register_verify_login(client, db, "auto_admin@example.com")
    admin = (await db.execute(select(User).where(User.id == admin_id))).scalar_one()
    admin.role = "admin"
    await db.commit()

    fake = AutoReviewResult(
        decision="approved", reason=None, cnp_score=1.0, face_score=0.9, details={},
    )
    # Override the API-layer trigger (which the stub_api_trigger fixture set up
    # to be a no-op) with an AsyncMock that returns the fake result. This is
    # what the admin endpoint awaits when it manually re-runs the pipeline.
    stub_api_trigger.side_effect = AsyncMock(return_value=fake)
    resp = await client.post(
        f"/api/v1/kyc/admin/auto-review/{user_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["decision"] == "approved"
    assert body["cnp_score"] == 1.0
    assert body["face_score"] == 0.9
