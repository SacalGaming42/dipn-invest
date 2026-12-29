import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.core.config import settings
from app.core.database import get_db
from app.core.limiter import _get_real_ip, limiter
from app.core.security import create_access_token, create_refresh_token, hash_token
from app.models.refresh_tokens import RefreshToken
from app.models.subscription import Subscription
from app.models.users import User
from app.schemas.auth import TokenResponse
from app.services.google_oauth import build_auth_url, exchange_code, get_user_info

router = APIRouter(prefix="/auth", tags=["oauth"])
logger = logging.getLogger(__name__)

_STATE_TTL = 600  # 10 minutes


class GoogleCallbackRequest(BaseModel):
    code: str
    state: str


@router.get("/oauth/google/start")
async def google_oauth_start(redis=Depends(get_redis)):
    if not settings.GOOGLE_OAUTH_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "google_oauth_not_configured", "code": 503},
        )
    state = secrets.token_urlsafe(32)
    await redis.set(f"oauth:state:{state}", "1", ex=_STATE_TTL)
    return {"url": build_auth_url(state)}


@router.post("/oauth/google/callback", response_model=TokenResponse)
@limiter.limit(settings.AUTH_OAUTH_RATE_LIMIT)
async def google_oauth_callback(
    body: GoogleCallbackRequest,
    request: Request,
    redis=Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    # Anti-CSRF: state must exist in Redis (one-time use)
    state_key = f"oauth:state:{body.state}"
    stored = await redis.get(state_key)
    if not stored:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_oauth_state", "code": 400},
        )
    await redis.delete(state_key)

    # Exchange authorization code for Google access token
    try:
        token_data = await exchange_code(body.code)
    except Exception:
        logger.exception("Google token exchange failed")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "google_token_exchange_failed", "code": 400},
        )

    # Fetch Google profile
    try:
        google_user = await get_user_info(token_data["access_token"])
    except Exception:
        logger.exception("Google userinfo fetch failed")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "google_userinfo_failed", "code": 400},
        )

    google_id: str = google_user.get("sub", "")
    email: str = google_user.get("email", "").lower()
    full_name: str | None = google_user.get("name")

    if not google_id or not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "google_missing_profile_fields", "code": 400},
        )

    # 1. Try finding by google_id (returning user)
    result = await db.execute(select(User).where(User.google_id == google_id))
    user = result.scalar_one_or_none()

    if not user:
        # 2. Try linking to existing email account. Only when both sides have
        # proven ownership of the address: Google must report the email as
        # verified, and the local account must have completed its own email
        # verification — otherwise someone who registers an unverified local
        # account with a victim's address (or a Google account with an
        # unverified alias) could be linked into the wrong account.
        if not google_user.get("email_verified", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"error": "google_email_not_verified", "code": 403},
            )
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user:
            if not user.email_verified:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={"error": "email_not_verified", "code": 403},
                )
            user.google_id = google_id
            logger.info("GOOGLE_OAUTH_LINKED user_id=%s google_id=%s", user.id, google_id)
        else:
            # 3. New user — no password (Google-only account)
            now = datetime.now(timezone.utc)
            user = User(
                email=email,
                password_hash=None,
                full_name=full_name,
                google_id=google_id,
                email_verified=True,
                email_verified_at=now,
            )
            db.add(user)
            await db.flush()
            # Same free-tier row /auth/register creates — without it the user
            # has no subscription record at all (#150 backfill bug class).
            db.add(Subscription(user_id=user.id, tier="free",
                                billing_cycle="monthly", status="active"))
            logger.info("GOOGLE_OAUTH_REGISTER user_id=%s email=%s", user.id, email)

    if not user.is_active:
        # Accounts pending GDPR deletion must not reveal they exist — mirror
        # the silent 401 the password login path returns.
        if user.deletion_requested_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error": "invalid_credentials", "code": 401},
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "account_disabled", "code": 403},
        )

    raw_refresh = create_refresh_token(user.id)
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        user_agent=request.headers.get("user-agent"),
        ip_address=_get_real_ip(request),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    ))
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=raw_refresh,
    )
