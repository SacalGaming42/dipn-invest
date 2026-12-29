"""
Integration tests for #213 — audit archival loop (R2 upload).

Covers:
  - _archive_old_events skips when R2_BUCKET_NAME is empty (fail-safe)
  - _archive_old_events skips when no events are older than 30 days
  - _archive_old_events uploads JSONL to R2 and purges local rows
  - _archive_old_events does NOT purge local rows when R2 upload raises
"""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from app.models.audit_events import AuditEvent
from app.services.audit_logger import _archive_old_events


def _make_old_event(user_id: int = 1) -> AuditEvent:
    return AuditEvent(
        event_type="login",
        user_id=user_id,
        ip_address="1.2.3.4",
        payload=None,
        created_at=datetime.now(timezone.utc) - timedelta(days=40),
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

async def test_archive_skips_when_no_bucket(db, session_factory):
    """No R2_BUCKET_NAME → warning, no rows deleted."""
    event = _make_old_event()
    db.add(event)
    await db.commit()

    with patch("app.services.audit_logger.AsyncSessionLocal", session_factory), \
         patch("app.core.config.settings") as mock_settings:
        mock_settings.R2_BUCKET_NAME = ""
        result = await _archive_old_events()

    assert result == 0
    remaining = (await db.execute(select(AuditEvent).where(AuditEvent.id == event.id))).scalar_one_or_none()
    assert remaining is not None

    await db.delete(event)
    await db.commit()


async def test_archive_skips_when_no_old_events(db, session_factory):
    """All events are recent (<30 days) → nothing archived."""
    recent = AuditEvent(
        event_type="login",
        user_id=99,
        ip_address="1.2.3.4",
        payload=None,
        created_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    db.add(recent)
    await db.commit()

    with patch("app.services.audit_logger.AsyncSessionLocal", session_factory), \
         patch("app.core.config.settings") as mock_settings, \
         patch("app.services.audit_logger._upload_jsonl", new_callable=AsyncMock) as mock_upload:
        mock_settings.R2_BUCKET_NAME = "test-bucket"
        mock_settings.R2_ACCOUNT_ID = "acc"
        mock_settings.R2_ACCESS_KEY_ID = "key"
        mock_settings.R2_SECRET_ACCESS_KEY = "secret"
        result = await _archive_old_events()

    mock_upload.assert_not_called()
    assert result == 0

    await db.delete(recent)
    await db.commit()


async def test_archive_uploads_and_purges(db, session_factory):
    """Old events → uploaded as JSONL to R2 → purged from local DB."""
    old1 = _make_old_event(user_id=10)
    old2 = _make_old_event(user_id=11)
    db.add_all([old1, old2])
    await db.commit()

    captured: list[bytes] = []

    async def _fake_upload(account_id, access_key, secret_key, bucket, key, body):
        captured.append(body)

    with patch("app.services.audit_logger.AsyncSessionLocal", session_factory), \
         patch("app.core.config.settings") as mock_settings, \
         patch("app.services.audit_logger._upload_jsonl", side_effect=_fake_upload):
        mock_settings.R2_BUCKET_NAME = "test-bucket"
        mock_settings.R2_ACCOUNT_ID = "acc"
        mock_settings.R2_ACCESS_KEY_ID = "key"
        mock_settings.R2_SECRET_ACCESS_KEY = "secret"
        result = await _archive_old_events()

    assert result == 2

    assert len(captured) == 1
    lines = captured[0].decode().strip().split("\n")
    assert len(lines) == 2
    parsed = [json.loads(ln) for ln in lines]
    event_types = {r["event_type"] for r in parsed}
    assert event_types == {"login"}

    gone1 = (await db.execute(select(AuditEvent).where(AuditEvent.id == old1.id))).scalar_one_or_none()
    gone2 = (await db.execute(select(AuditEvent).where(AuditEvent.id == old2.id))).scalar_one_or_none()
    assert gone1 is None
    assert gone2 is None


async def test_archive_preserves_rows_on_upload_failure(db, session_factory):
    """If R2 upload raises, local rows must NOT be deleted (fail-safe)."""
    import botocore.exceptions

    old = _make_old_event(user_id=20)
    db.add(old)
    await db.commit()

    async def _failing_upload(*args, **kwargs):
        raise botocore.exceptions.BotoCoreError()

    with patch("app.services.audit_logger.AsyncSessionLocal", session_factory), \
         patch("app.core.config.settings") as mock_settings, \
         patch("app.services.audit_logger._upload_jsonl", side_effect=_failing_upload):
        mock_settings.R2_BUCKET_NAME = "test-bucket"
        mock_settings.R2_ACCOUNT_ID = "acc"
        mock_settings.R2_ACCESS_KEY_ID = "key"
        mock_settings.R2_SECRET_ACCESS_KEY = "secret"
        with pytest.raises(botocore.exceptions.BotoCoreError):
            await _archive_old_events()

    still_there = (await db.execute(select(AuditEvent).where(AuditEvent.id == old.id))).scalar_one_or_none()
    assert still_there is not None

    await db.delete(old)
    await db.commit()
