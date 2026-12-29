"""Notification publish helper — issue #33.

Other services call `publish_notification()` to enqueue a notification event.
The actual delivery (email + FCM + DB persist) is handled by notifications/worker.py.
"""
import json
import logging
from enum import StrEnum
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

REDIS_CHANNEL = "notifications"


class NotificationType(StrEnum):
    PRICE_ALERT = "price_alert"
    ORDER_FILLED = "order_filled"
    ORDER_REJECTED = "order_rejected"
    SUBSCRIPTION = "subscription"
    DIVIDEND = "dividend"
    KYC = "kyc"
    SYSTEM = "system"


async def publish_notification(
    redis: aioredis.Redis,
    *,
    user_id: int,
    notification_type: NotificationType | str,
    title: str,
    body: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """Publish a notification event to the Redis channel consumed by the worker."""
    payload = {
        "user_id": user_id,
        "type": str(notification_type),
        "title": title,
        "body": body,
        "extra": extra or {},
    }
    try:
        await redis.publish(REDIS_CHANNEL, json.dumps(payload))
    except Exception as exc:
        # Notifications must never crash the caller
        logger.error("Failed to publish notification for user %s: %s", user_id, exc)
