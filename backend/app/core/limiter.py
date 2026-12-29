import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.security import decode_token

logger = logging.getLogger(__name__)


def _get_real_ip(request: Request) -> str:
    # X-Forwarded-For is client-controlled except for the entries appended by
    # our own proxies. Counting TRUSTED_PROXY_COUNT from the right yields the
    # address the *trusted* proxy saw; taking the leftmost entry would let any
    # client spoof a fresh "IP" per request and rotate rate-limit keys at will.
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for and settings.TRUSTED_PROXY_COUNT > 0:
        parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
        if parts:
            return parts[max(len(parts) - settings.TRUSTED_PROXY_COUNT, 0)]
    return request.client.host if request.client else "unknown"


def _get_rate_limit_key(request: Request) -> str:
    # Authed endpoints key on user_id so corporate NAT users (same public IP)
    # don't deplete each other's quota. Anonymous endpoints fall back to IP.
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        payload = decode_token(auth[7:])
        sub = payload.get("sub")
        if sub:
            return f"user:{sub}"
    ip = _get_real_ip(request)
    if ip == "unknown":
        logger.warning("Rate limit key fallback to 'unknown' — no auth token or client IP on %s", request.url.path)
    return ip


limiter = Limiter(
    key_func=_get_rate_limit_key,
    storage_uri=settings.REDIS_URL,
    # Redis down → fall back to per-process in-memory counters instead of
    # disabling auth throttling entirely (don't fail open on brute-force paths).
    in_memory_fallback_enabled=True,
)


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    ip = _get_real_ip(request)
    logger.warning("Rate limit exceeded — ip=%s path=%s limit=%s", ip, request.url.path, exc.detail)
    return JSONResponse(
        status_code=429,
        content={
            "error": "rate_limit_exceeded",
            "code": "RATE_LIMIT_EXCEEDED",
            "message": f"Prea multe cereri. Limită depășită: {exc.detail}.",
        },
        headers={"Retry-After": "60"},
    )
