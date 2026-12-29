import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.limiter import limiter
from app.core.security import (
    create_account_recovery_token,
    create_email_change_token,
    create_email_verify_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.services.email import (
    send_account_recovery_email,
    send_email_change_email,
    send_password_reset_email,
    send_verification_email,
)
from app.models.orders import Order
from app.models.refresh_tokens import RefreshToken
from app.models.users import User
from app.schemas.account import (
    ChangeEmailRequest,
    ChangePasswordRequest,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    RecoverAccountRequest,
    ResetPasswordRequest,
    SessionResponse,
    UpdateProfileRequest,
    VerifyEmailRequest,
)
from app.schemas.auth import UserResponse

router = APIRouter(prefix="/auth", tags=["account"])
logger = logging.getLogger(__name__)


async def _revoke_live_orders(user_id: int, goldring_order_ids: list[str]) -> None:
    from app.services import goldring_client

    api_key = settings.GOLDRING_API_KEY or "mock"
    for gid in goldring_order_ids:
        for attempt in range(1, 3):
            try:
                await goldring_client.cancel_order(api_key=api_key, goldring_order_id=gid)
                logger.info("ACCOUNT_DELETE revoked GoldRing order %s user_id=%s", gid, user_id)
                break
            except Exception as exc:
                logger.warning(
                    "ACCOUNT_DELETE cancel attempt %d/2 failed for order %s user_id=%s: %s",
                    attempt, gid, user_id, exc,
                )

_RESET_TOKEN_EXPIRE_MINUTES = 60
_RESET_TOKEN_REDIS_PREFIX = "pwreset:"


async def _issue_reset_token(user: User, redis) -> str:
    """Opaque, server-side, single-use reset token.

    Only the SHA-256 of the token is stored (Redis, 60-min TTL), so neither a
    DB/Redis dump nor a forged JWT can produce a usable reset link. Consumed
    atomically in reset_password via GETDEL.
    """
    raw = secrets.token_urlsafe(32)
    await redis.set(
        f"{_RESET_TOKEN_REDIS_PREFIX}{hash_token(raw)}",
        str(user.id),
        ex=_RESET_TOKEN_EXPIRE_MINUTES * 60,
    )
    return raw


# ── Profile ───────────────────────────────────────────────────────────────────

_PHOTO_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
_PHOTO_MAX_BYTES = 5 * 1024 * 1024  # 5 MB


def _photo_dir() -> Path:
    p = Path(settings.UPLOAD_DIR) / "profiles"
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.patch("/me", response_model=UserResponse)
async def update_profile(
    body: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if body.full_name is not None:
        current_user.full_name = body.full_name
    if body.language is not None:
        current_user.language = body.language
    if body.dark_mode is not None:
        current_user.dark_mode = body.dark_mode
    if body.phone is not None:
        current_user.phone = body.phone
    if body.birth_date is not None:
        current_user.birth_date = body.birth_date
    if body.gender is not None:
        current_user.gender = body.gender

    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.post("/me/photo", response_model=UserResponse)
async def update_profile_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if file.content_type not in _PHOTO_ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"error": "unsupported_media_type", "allowed": list(_PHOTO_ALLOWED_TYPES)},
        )

    data = await file.read()
    if len(data) > _PHOTO_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error": "file_too_large", "max_mb": 5},
        )

    ext = file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "jpg"
    filename = f"{current_user.id}_{uuid.uuid4().hex}.{ext}"
    dest = _photo_dir() / filename
    dest.write_bytes(data)

    current_user.profile_photo_url = f"/uploads/profiles/{filename}"
    await db.commit()
    await db.refresh(current_user)
    return current_user


# ── Change password ───────────────────────────────────────────────────────────

@router.post("/me/change-password", status_code=status.HTTP_200_OK)
@limiter.limit(settings.AUTH_CHANGE_PASSWORD_RATE_LIMIT)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "email_not_verified", "code": "EMAIL_NOT_VERIFIED"},
        )
    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_current_password", "code": 401},
        )
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "new_password_same_as_current", "code": 422},
        )
    current_user.password_hash = hash_password(body.new_password)
    await db.commit()
    return {"message": "password_changed"}


# ── Delete account (#46 — GDPR right to be forgotten) ────────────────────────

@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "email_not_verified", "code": "EMAIL_NOT_VERIFIED"},
        )
    if str(body.email).lower() != current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_credentials", "code": 401},
        )
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_password", "code": 401},
        )

    if current_user.mfa_enabled:
        import pyotp
        if not body.totp_code:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error": "totp_code_required", "code": 422},
            )
        totp = pyotp.TOTP(current_user.mfa_secret)
        if not totp.verify(body.totp_code, valid_window=1):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error": "invalid_totp", "code": 401},
            )

    now = datetime.now(timezone.utc)
    current_user.deletion_requested_at = now
    current_user.is_active = False

    # Revoke all active refresh tokens (log user out of all devices immediately)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.is_revoked.is_(False),
        )
    )
    for token in result.scalars().all():
        token.is_revoked = True

    # Cancel active live GoldRing orders in background (timeout 10s per order, retry×1)
    live_orders_result = await db.execute(
        select(Order).where(
            Order.user_id == current_user.id,
            Order.is_paper.is_(False),
            Order.goldring_order_id.isnot(None),
            Order.status.in_(["pending", "submitted"]),
        )
    )
    live_orders = live_orders_result.scalars().all()
    if live_orders:
        background_tasks.add_task(
            _revoke_live_orders, current_user.id, [o.goldring_order_id for o in live_orders]
        )

    recovery_token = create_account_recovery_token(current_user.id)
    background_tasks.add_task(send_account_recovery_email, current_user.email, recovery_token)
    logger.info("ACCOUNT_DELETION_REQUESTED user_id=%s", current_user.id)

    await db.commit()


@router.post("/recover-account", status_code=status.HTTP_200_OK)
async def recover_account(
    body: RecoverAccountRequest,
    db: AsyncSession = Depends(get_db),
):
    payload = decode_token(body.token)
    if payload.get("type") != "account_recovery" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_recovery_token", "code": 400},
        )

    result = await db.execute(select(User).where(User.id == int(payload["sub"])))
    user = result.scalar_one_or_none()

    if not user or not user.deletion_requested_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_recovery_token", "code": 400},
        )

    # Token expiry is 30 days (enforced by JWT exp), but double-check deletion window
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    deletion_at = user.deletion_requested_at
    if deletion_at.tzinfo is None:
        deletion_at = deletion_at.replace(tzinfo=timezone.utc)
    if deletion_at < cutoff:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"error": "recovery_window_expired", "code": 410},
        )

    user.is_active = True
    user.deletion_requested_at = None
    await db.commit()
    return {"message": "account_recovered"}


# ── Forgot / reset password ───────────────────────────────────────────────────

@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(settings.AUTH_FORGOT_PASSWORD_RATE_LIMIT)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if user and user.is_active:
        token = await _issue_reset_token(user, redis)
        # Fire-and-forget — Gmail SMTP handshake can take 5-15s and shouldn't
        # block the HTTP response. Errors get logged in send_email itself.
        background_tasks.add_task(send_password_reset_email, user.email, token)

    # Always 204 — never reveal whether email exists (prevents enumeration)


@router.post("/reset-password", status_code=status.HTTP_200_OK)
@limiter.limit(settings.AUTH_RESET_PASSWORD_RATE_LIMIT)
async def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
):
    # GETDEL makes consumption atomic — a second submit of the same link (or
    # a replay of a leaked one) finds nothing.
    user_id_raw = await redis.getdel(f"{_RESET_TOKEN_REDIS_PREFIX}{hash_token(body.token)}")
    if not user_id_raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_reset_token", "code": 400},
        )

    result = await db.execute(select(User).where(User.id == int(user_id_raw)))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_reset_token", "code": 400},
        )

    user.password_hash = hash_password(body.new_password)
    # A reset usually means the password (or mailbox) was compromised —
    # invalidate every existing session.
    await db.execute(
        sa_update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False))
        .values(is_revoked=True)
    )
    await db.commit()
    return {"message": "password_reset"}


# ── Email verification (#44) ──────────────────────────────────────────────────

@router.post("/verify-email", status_code=status.HTTP_200_OK)
async def verify_email(
    body: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
):
    payload = decode_token(body.token)
    if payload.get("type") != "email_verify" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_verification_token", "code": 400},
        )

    result = await db.execute(select(User).where(User.id == int(payload["sub"])))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_verification_token", "code": 400},
        )

    if user.email_verified:
        return {"message": "email_already_verified"}

    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "email_verified"}


@router.post("/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(settings.AUTH_RESEND_VERIFICATION_RATE_LIMIT)
async def resend_verification(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
):
    if current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "email_already_verified", "code": 409},
        )

    token = create_email_verify_token(current_user.id)
    background_tasks.add_task(send_verification_email, current_user.email, token)


# ── Change email (#44) ────────────────────────────────────────────────────────

@router.post("/me/change-email", status_code=status.HTTP_204_NO_CONTENT)
async def request_email_change(
    body: ChangeEmailRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "email_not_verified", "code": "EMAIL_NOT_VERIFIED"},
        )
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_password", "code": 401},
        )

    new_email = str(body.new_email).lower()

    if new_email == current_user.email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "new_email_same_as_current", "code": 422},
        )

    existing = await db.execute(select(User).where(User.email == new_email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "email_taken", "code": 409},
        )

    current_user.pending_email = new_email
    await db.commit()

    token = create_email_change_token(current_user.id, new_email)
    background_tasks.add_task(send_email_change_email, new_email, token)


@router.post("/confirm-email-change", status_code=status.HTTP_200_OK)
async def confirm_email_change(
    body: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
):
    payload = decode_token(body.token)
    if payload.get("type") != "email_change" or not payload.get("sub") or not payload.get("new_email"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_email_change_token", "code": 400},
        )

    result = await db.execute(select(User).where(User.id == int(payload["sub"])))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_email_change_token", "code": 400},
        )

    new_email = payload["new_email"]

    # Guard: pending_email must still match (user didn't request another change in between)
    if user.pending_email != new_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "email_change_token_superseded", "code": 400},
        )

    existing = await db.execute(select(User).where(User.email == new_email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "email_taken", "code": 409},
        )

    user.email = new_email
    user.pending_email = None
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "email_changed"}


# ── Sessions / devices (#45) ──────────────────────────────────────────────────

@router.get("/me/sessions", response_model=list[SessionResponse])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > now,
        )
    )
    return result.scalars().all()


@router.delete("/me/sessions", status_code=status.HTTP_200_OK)
async def revoke_all_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.is_revoked.is_(False),
        )
    )
    tokens = result.scalars().all()
    for t in tokens:
        t.is_revoked = True
    await db.commit()
    return {"message": "all_sessions_revoked", "count": len(tokens)}


@router.delete("/me/sessions/{session_id}", status_code=status.HTTP_200_OK)
async def revoke_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.id == session_id,
            RefreshToken.user_id == current_user.id,
        )
    )
    token = result.scalar_one_or_none()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "session_not_found", "code": 404},
        )

    token.is_revoked = True
    await db.commit()
    return {"message": "session_revoked"}
