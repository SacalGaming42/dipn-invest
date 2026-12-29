"""
Daily GDPR anonymization job.

Finds users whose 30-day cool-off has expired and anonymizes their PII
in-place so that foreign keys (orders, audit logs) are preserved.
Called once per day from the FastAPI lifespan scheduler.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.users import User

logger = logging.getLogger(__name__)

_COOL_OFF_DAYS = 30


async def anonymize_expired_deletions() -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=_COOL_OFF_DAYS)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(User).where(
                User.deletion_requested_at.isnot(None),
                User.deletion_requested_at < cutoff,
                User.is_active.is_(False),
            )
        )
        users = result.scalars().all()

        for user in users:
            anon_email = f"deleted-{user.id}@dipn.local"
            logger.info("GDPR_ANONYMIZE user_id=%s old_email=REDACTED", user.id)

            user.email = anon_email
            user.password_hash = ""
            user.full_name = None
            user.mfa_secret = None
            user.mfa_enabled = False
            user.pending_email = None
            user.deletion_requested_at = None  # mark as fully anonymized

            # TODO: send final confirmation email before wiping (needs email stored elsewhere briefly)

        await db.commit()

    return len(users)


async def run_daily_loop() -> None:
    """Infinite loop — sleeps 24 h between runs. Started from FastAPI lifespan."""
    while True:
        try:
            count = await anonymize_expired_deletions()
            if count:
                logger.info("GDPR_ANONYMIZE_DONE anonymized=%d", count)
        except Exception:
            logger.exception("GDPR anonymization job failed")
        await asyncio.sleep(86_400)  # 24 h
