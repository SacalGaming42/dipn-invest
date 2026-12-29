"""Notifications worker — issues #33 #78 #285.

Subscribes to Redis channel 'notifications', then for each event:
  1. Persists a row to the `notifications` DB table
  2. Sends an SMTP email
  3. Sends FCM pushes to all registered device tokens for the user

Also runs a daily background task that:
  - Finds subscriptions expiring within 7 days and notifies users

Run standalone:
    python -m notifications.worker

Or via Docker Compose as the `notifications` service.
"""
import asyncio
import json
import logging
import os
import smtplib
import ssl
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from typing import Any

import httpx
import redis.asyncio as aioredis
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
DATABASE_URL = os.environ.get("DATABASE_URL", "").replace(
    "mysql+pymysql://", "mysql+aiomysql://"
)
REDIS_CHANNEL = "notifications"

# Email provider auto-routing — matches app/services/email.py logic.
# Resend wins if RESEND_API_KEY is set (HTTPS API, works on Railway/PaaS
# that block outbound SMTP). SMTP is the fallback for local dev (MailHog).
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
RESEND_FROM = os.environ.get("RESEND_FROM", "onboarding@resend.dev")

SMTP_HOST = os.environ.get("SMTP_HOST", "localhost")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "1025"))  # 1025 = MailHog default
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM") or os.environ.get("EMAIL_FROM", "noreply@dipn-invest.ro")

# Firebase Admin SDK config — when FIREBASE_CREDENTIALS_JSON is set, uses
# the Admin SDK to send multi-device pushes.  Falls back to no-op if absent.
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "")
FIREBASE_CREDENTIALS_JSON = os.environ.get("FIREBASE_CREDENTIALS_JSON", "")

_firebase_app = None


def _get_firebase_app():
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    if not FIREBASE_CREDENTIALS_JSON or not FIREBASE_PROJECT_ID:
        return None
    try:
        import json as _json
        import firebase_admin
        from firebase_admin import credentials as fb_credentials
        cred_dict = _json.loads(FIREBASE_CREDENTIALS_JSON)
        cred = fb_credentials.Certificate(cred_dict)
        _firebase_app = firebase_admin.initialize_app(cred)
        logger.info("Firebase Admin SDK initialized for project %s", FIREBASE_PROJECT_ID)
    except Exception as exc:
        logger.error("Firebase Admin SDK init failed: %s", exc)
        return None
    return _firebase_app


# ---------------------------------------------------------------------------
# Email delivery
# ---------------------------------------------------------------------------

async def _send_via_resend(to_address: str, subject: str, body: str) -> None:
    """Send via Resend HTTPS API — required on Railway (SMTP outbound blocked)."""
    html = body.replace("\n", "<br>")
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": RESEND_FROM,
                "to": [to_address],
                "subject": subject,
                "html": f"<p>{html}</p>",
            },
        )
        resp.raise_for_status()


def _send_via_smtp(to_address: str, subject: str, body: str) -> None:
    """Synchronous SMTP send — local dev fallback (MailHog, etc.)."""
    msg = EmailMessage()
    msg["From"] = SMTP_FROM
    msg["To"] = to_address
    msg["Subject"] = subject
    msg.set_content(body)

    use_tls = SMTP_PORT == 465
    use_starttls = SMTP_PORT == 587

    if use_tls:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            if use_starttls:
                server.starttls()
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)


async def _send_email(to_address: str, subject: str, body: str) -> None:
    """Provider auto-routing: Resend if configured, SMTP fallback for local dev.
    Mirrors backend/app/services/email.py logic."""
    provider = "resend" if RESEND_API_KEY else "smtp"
    try:
        if provider == "resend":
            await _send_via_resend(to_address, subject, body)
        else:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, _send_via_smtp, to_address, subject, body)
        logger.info("EMAIL_SENT provider=%s to=%s subject=%s", provider, to_address, subject)
    except Exception:
        logger.exception("EMAIL_FAILED provider=%s to=%s subject=%s", provider, to_address, subject)


# ---------------------------------------------------------------------------
# FCM push delivery
# ---------------------------------------------------------------------------

async def _get_user_fcm_tokens(user_id: int) -> list[str]:
    """Return all FCM device tokens registered for the user."""
    if _async_session is None:
        return []
    try:
        async with _async_session() as session:
            rows = await session.execute(
                sa.text("SELECT token FROM fcm_devices WHERE user_id = :uid"),
                {"uid": user_id},
            )
            return [r[0] for r in rows.fetchall()]
    except Exception as exc:
        logger.error("Failed to fetch FCM tokens for user %s: %s", user_id, exc)
        return []


async def _invalidate_fcm_token(token: str) -> None:
    """Remove a token that FCM reported as invalid."""
    if _async_session is None:
        return
    try:
        async with _async_session() as session:
            await session.execute(
                sa.text("DELETE FROM fcm_devices WHERE token = :token"),
                {"token": token},
            )
            await session.commit()
    except Exception as exc:
        logger.error("Failed to invalidate FCM token: %s", exc)


async def _send_fcm_push_to_token(token: str, title: str, body: str) -> bool:
    """Send FCM push to a single token via Firebase Admin SDK.
    Returns False if the token is invalid and should be removed."""
    fb_app = _get_firebase_app()
    if fb_app is None:
        return True
    try:
        from firebase_admin import messaging
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            token=token,
        )
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, messaging.send, message)
        logger.info("FCM push sent to token %s…", token[:8])
        return True
    except Exception as exc:
        exc_str = str(exc)
        if "InvalidRegistration" in exc_str or "NotRegistered" in exc_str:
            logger.warning("FCM token %s… is invalid — will be removed", token[:8])
            return False
        logger.error("FCM push failed for token %s…: %s", token[:8], exc)
        return True


async def _send_fcm_push_to_user(user_id: int, title: str, body: str) -> None:
    """Send FCM push to all registered devices for the user."""
    tokens = await _get_user_fcm_tokens(user_id)
    for token in tokens:
        valid = await _send_fcm_push_to_token(token, title, body)
        if not valid:
            await _invalidate_fcm_token(token)


# ---------------------------------------------------------------------------
# DB persist
# ---------------------------------------------------------------------------

_engine: Any = None
_async_session: Any = None


def _init_db() -> None:
    global _engine, _async_session
    if not DATABASE_URL:
        logger.warning("DATABASE_URL not set — notifications will not be persisted")
        return
    _engine = create_async_engine(DATABASE_URL, echo=False)
    _async_session = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


async def _persist_notification(
    user_id: int,
    notification_type: str,
    title: str,
    body: str,
) -> None:
    if _async_session is None:
        return
    try:
        async with _async_session() as session:
            await session.execute(
                sa.text(
                    "INSERT INTO notifications (user_id, type, title, body, `read`, sent_at)"
                    " VALUES (:user_id, :type, :title, :body, 0, :sent_at)"
                ),
                {
                    "user_id": user_id,
                    "type": notification_type,
                    "title": title,
                    "body": body,
                    "sent_at": datetime.now(timezone.utc),
                },
            )
            await session.commit()
    except Exception as exc:
        logger.error("DB persist failed for user %s: %s", user_id, exc)


# ---------------------------------------------------------------------------
# Event handler
# ---------------------------------------------------------------------------

async def _get_user_email(user_id: int) -> str | None:
    """Look up the user's email from the DB. Returns None if unavailable."""
    if _async_session is None:
        return None
    try:
        async with _async_session() as session:
            row = await session.execute(
                sa.text("SELECT email FROM users WHERE id = :uid"),
                {"uid": user_id},
            )
            result = row.first()
            return result[0] if result else None
    except Exception as exc:
        logger.error("Failed to look up email for user %s: %s", user_id, exc)
        return None


async def _handle_event(raw: str) -> None:
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Received non-JSON message on channel: %s", raw[:200])
        return

    user_id: int = event.get("user_id", 0)
    notification_type: str = event.get("type", "system")
    title: str = event.get("title", "")
    body: str = event.get("body", "")
    extra: dict = event.get("extra", {})

    logger.info("Handling notification type=%s user=%s", notification_type, user_id)

    # 1. Persist to DB
    await _persist_notification(user_id, notification_type, title, body)

    # 2. Resolve email — prefer explicit extra["email"], fall back to DB lookup
    email_address = extra.get("email") or await _get_user_email(user_id)
    if email_address:
        await _send_email(email_address, title, body)

    # 3. FCM push to all registered devices
    await _send_fcm_push_to_user(user_id, title, body)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

async def _check_expiring_subscriptions() -> None:
    """Notify users whose subscription renews within 7 days. Runs daily."""
    if _async_session is None:
        return
    try:
        now = datetime.now(timezone.utc)
        soon = now + timedelta(days=7)
        async with _async_session() as session:
            rows = await session.execute(
                sa.text(
                    "SELECT s.user_id, s.next_billing_date, s.billing_cycle, u.email "
                    "FROM subscriptions s JOIN users u ON u.id = s.user_id "
                    "WHERE s.tier = 'premium' AND s.status = 'active' "
                    "AND s.next_billing_date BETWEEN :now AND :soon"
                ),
                {"now": now, "soon": soon},
            )
            subs = rows.fetchall()

        for row in subs:
            user_id, billing_date, billing_cycle, email = row
            days_left = (billing_date - now).days + 1
            title = "Abonamentul tău Premium expiră în curând"
            body = (
                f"Abonamentul Premium ({billing_cycle}) se reînnoiește în {days_left} "
                f"{'zi' if days_left == 1 else 'zile'}, pe {billing_date.strftime('%d.%m.%Y')}."
            )
            await _persist_notification(user_id, "subscription_expiring", title, body)
            if email:
                await _send_email(email, title, body)
            logger.info("Expiry reminder sent to user %s (%d days left)", user_id, days_left)
    except Exception as exc:
        logger.error("Expiry check failed: %s", exc)


async def _expiry_check_loop() -> None:
    """Run expiry check once at startup then every 24 hours."""
    while True:
        await _check_expiring_subscriptions()
        await asyncio.sleep(86400)


async def main() -> None:
    _init_db()
    redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    pubsub = redis.pubsub()
    await pubsub.subscribe(REDIS_CHANNEL)
    logger.info("Notifications worker started — listening on '%s'", REDIS_CHANNEL)

    expiry_task = asyncio.create_task(_expiry_check_loop())

    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            await _handle_event(message["data"])
    except asyncio.CancelledError:
        pass
    finally:
        expiry_task.cancel()
        await pubsub.unsubscribe(REDIS_CHANNEL)
        await redis.aclose()
        logger.info("Notifications worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
