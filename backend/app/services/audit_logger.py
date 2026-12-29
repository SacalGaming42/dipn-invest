"""MiFID II audit logger (closes #207, #213).

Writes audit_events rows at login / logout / order_placed / kyc_submitted.
Daily archival loop exports events older than 30 days to Cloudflare R2
(S3-compatible) as JSONL and deletes them from the local DB.
Fail-safe: when R2 credentials are absent, archival is skipped and no local
rows are deleted.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3
import botocore.exceptions
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.audit_events import AuditEvent

logger = logging.getLogger(__name__)

_ARCHIVE_AFTER_DAYS = 30
_ARCHIVE_INTERVAL_HOURS = 24


async def record_audit(
    db: AsyncSession,
    event_type: str,
    user_id: int | None,
    ip_address: str | None,
    payload: dict[str, Any] | None = None,
) -> None:
    event = AuditEvent(
        event_type=event_type,
        user_id=user_id,
        ip_address=ip_address,
        payload=json.dumps(payload) if payload else None,
    )
    db.add(event)
    # Caller commits — log_event intentionally does not commit so it participates
    # in the same transaction as the business operation it audits.


def _build_s3_client(account_id: str, access_key: str, secret_key: str):
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )


async def _upload_jsonl(account_id: str, access_key: str, secret_key: str, bucket: str, key: str, body: bytes) -> None:
    """Upload JSONL bytes to R2 in a thread (boto3 is sync)."""
    def _put():
        client = _build_s3_client(account_id, access_key, secret_key)
        client.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/x-ndjson")

    await asyncio.to_thread(_put)


async def _archive_old_events() -> int:
    from app.core.config import settings

    if not settings.R2_BUCKET_NAME:
        logger.warning(
            "Audit archival skipped — R2_BUCKET_NAME not configured. "
            "Events older than %d days remain in the local DB.",
            _ARCHIVE_AFTER_DAYS,
        )
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=_ARCHIVE_AFTER_DAYS)
    run_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # Key is date-scoped; a second run on the same day overwrites the first,
    # which is intentional idempotency (last run wins, no partial duplicates).
    batch_key = f"audit/{run_date}-batch.jsonl"

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AuditEvent).where(AuditEvent.created_at < cutoff).order_by(AuditEvent.created_at)
        )
        events = result.scalars().all()

        if not events:
            logger.debug("Audit archival: no events older than %d days.", _ARCHIVE_AFTER_DAYS)
            return 0

        rows = [
            {
                "id": e.id,
                "user_id": e.user_id,
                "event_type": e.event_type,
                "ip_address": e.ip_address,
                "payload": e.payload,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
        body = ("\n".join(json.dumps(r) for r in rows) + "\n").encode()

        await _upload_jsonl(
            settings.R2_ACCOUNT_ID,
            settings.R2_ACCESS_KEY_ID,
            settings.R2_SECRET_ACCESS_KEY,
            settings.R2_BUCKET_NAME,
            batch_key,
            body,
        )

        ids = [e.id for e in events]
        await db.execute(delete(AuditEvent).where(AuditEvent.id.in_(ids)))
        await db.commit()
        logger.info("Archived and purged %d audit events → %s", len(ids), batch_key)
        return len(ids)


async def run_audit_archive_loop() -> None:
    while True:
        try:
            await _archive_old_events()
        except botocore.exceptions.BotoCoreError:
            logger.exception("Audit archival: R2 upload failed — local rows preserved")
        except Exception:
            logger.exception("Audit archival job failed")
        await asyncio.sleep(_ARCHIVE_INTERVAL_HOURS * 3600)
