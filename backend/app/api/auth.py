import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.limiter import limiter
from app.core.logging import log_event
from app.services.email import send_verification_email
from app.core.security import (
    create_access_token,
    create_email_verify_token,
    create_mfa_pending_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.refresh_tokens import RefreshToken
from app.models.subscription import Subscription
from app.models.users import User
from app.services.audit_logger import record_audit
from app.core.limiter import _get_real_ip
from app.schemas.auth import (
    LoginRequest,
    MFALoginRequest,
    MFARequiredResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _mask_email(email: str) -> str:
    """`alice@example.com` -> `a***e@example.com`. Keeps logs useful without
    publishing the full address in case logs leak."""
    if not email or "@" not in email:
        return "-"
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        return f"{local[0]}*@{domain}"
    return f"{local[0]}***{local[-1]}@{domain}"


def _real_ip(request: Request) -> str | None:
    # Delegates to the trusted-proxy-aware helper so session metadata can't be
    # populated with a client-spoofed X-Forwarded-For value.
    ip = _get_real_ip(request)
    return None if ip == "unknown" else ip


def _store_refresh_token(user: User, raw_token: str, request: Request | None) -> RefreshToken:
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    return RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        user_agent=(request.headers.get("user-agent") if request else None),
        ip_address=(_real_ip(request) if request else None),
        expires_at=expires_at,
    )


# Constant-cost comparison target for logins against unknown emails — without
# it, the bcrypt verify is skipped entirely and the response-time difference
# leaks whether an email is registered.
_TIMING_EQUALIZER_HASH = hash_password("timing-equalizer-not-a-real-password")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.AUTH_REGISTER_RATE_LIMIT)
async def register(
    body: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    log_event(logger, "info", "auth.register_started",
              email=_mask_email(body.email), account_type=body.account_type)

    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        log_event(logger, "warning", "auth.register_rejected",
                  email=_mask_email(body.email), reason="email_taken")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "email_taken", "code": 409},
        )

    now = datetime.now(timezone.utc)
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        account_type=body.account_type,
        terms_accepted=True,
        terms_accepted_at=now,
    )
    if not settings.REQUIRE_EMAIL_VERIFICATION:
        # No point sending a verify email the user can't be required to click.
        user.email_verified = True
        user.email_verified_at = now
    db.add(user)
    await db.flush()  # get user.id before commit

    db.add(Subscription(user_id=user.id, tier="free", billing_cycle="monthly", status="active"))

    if settings.REQUIRE_EMAIL_VERIFICATION:
        verify_token = create_email_verify_token(user.id)
        background_tasks.add_task(send_verification_email, user.email, verify_token)

    await db.commit()
    await db.refresh(user)

    log_event(logger, "info", "auth.register_done",
              user_id=user.id, email=_mask_email(user.email),
              account_type=user.account_type,
              email_verified=user.email_verified,
              verification_email_sent=settings.REQUIRE_EMAIL_VERIFICATION)

    return user


@router.post("/login")
@limiter.limit(settings.AUTH_LOGIN_RATE_LIMIT)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not user.password_hash:
        verify_password(body.password, _TIMING_EQUALIZER_HASH)
        password_ok = False
    else:
        password_ok = verify_password(body.password, user.password_hash)

    if not password_ok:
        # Don't leak whether the email exists — log whichever we can without
        # confirming existence. Distinguish via `user_found` for forensics.
        log_event(logger, "warning", "auth.login_rejected",
                  email=_mask_email(body.email), reason="invalid_credentials",
                  user_found=user is not None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_credentials", "code": 401},
        )

    if not user.is_active:
        # Accounts pending GDPR deletion must not reveal they exist.
        # Return the same 401 as an invalid password would give.
        if user.deletion_requested_at is not None:
            log_event(logger, "warning", "auth.login_rejected",
                      user_id=user.id, reason="deletion_pending")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error": "invalid_credentials", "code": 401},
            )
        log_event(logger, "warning", "auth.login_rejected",
                  user_id=user.id, reason="account_disabled")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "account_disabled", "code": 403},
        )

    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        log_event(logger, "warning", "auth.login_rejected",
                  user_id=user.id, reason="email_not_verified")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "email_not_verified", "code": 403},
        )

    if user.mfa_enabled:
        log_event(logger, "info", "auth.login_mfa_required", user_id=user.id)
        return MFARequiredResponse(temp_token=create_mfa_pending_token(user.id))

    raw_refresh = create_refresh_token(user.id)
    db.add(_store_refresh_token(user, raw_refresh, request))
    await record_audit(db, "login", user.id, _get_real_ip(request))
    await db.commit()

    log_event(logger, "info", "auth.login_done", user_id=user.id, mfa=False)

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=raw_refresh,
    )


@router.post("/login/mfa", response_model=TokenResponse)
@limiter.limit(settings.AUTH_MFA_RATE_LIMIT)
async def login_mfa(body: MFALoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    import pyotp

    payload = decode_token(body.temp_token)
    if not payload or payload.get("type") != "mfa_pending":
        log_event(logger, "warning", "auth.login_mfa_rejected",
                  reason="invalid_temp_token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "invalid_token", "code": 401})

    result = await db.execute(select(User).where(User.id == int(payload["sub"])))
    user = result.scalar_one_or_none()

    if not user or not user.mfa_enabled or not user.mfa_secret:
        log_event(logger, "warning", "auth.login_mfa_rejected",
                  user_id=(user.id if user else None),
                  reason="mfa_not_configured")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "mfa_not_configured", "code": 401})

    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        log_event(logger, "warning", "auth.login_mfa_rejected",
                  user_id=user.id, reason="email_not_verified")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "email_not_verified", "code": 403},
        )

    totp = pyotp.TOTP(user.mfa_secret)
    if not totp.verify(body.totp_code, valid_window=1):
        log_event(logger, "warning", "auth.login_mfa_rejected",
                  user_id=user.id, reason="invalid_totp")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "invalid_totp", "code": 401})

    raw_refresh = create_refresh_token(user.id)
    db.add(_store_refresh_token(user, raw_refresh, request))
    await record_audit(db, "login", user.id, _get_real_ip(request))
    await db.commit()

    log_event(logger, "info", "auth.login_done", user_id=user.id, mfa=True)

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=raw_refresh,
    )


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(settings.AUTH_REFRESH_RATE_LIMIT)
async def refresh(body: RefreshRequest, request: Request, db: AsyncSession = Depends(get_db)):
    payload = decode_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        log_event(logger, "warning", "auth.refresh_rejected",
                  reason="invalid_jwt")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "invalid_refresh_token", "code": 401})

    token_hash = hash_token(body.refresh_token)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > datetime.now(timezone.utc),
        )
    )
    stored = result.scalar_one_or_none()

    if not stored:
        # A known-but-revoked token being replayed means either the client is
        # badly out of sync or the token was stolen and already rotated by the
        # thief. Standard mitigation: revoke the user's entire token family so
        # both parties have to re-authenticate.
        replayed = (await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )).scalar_one_or_none()
        if replayed and replayed.is_revoked:
            await db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == replayed.user_id,
                    RefreshToken.is_revoked.is_(False),
                )
                .values(is_revoked=True)
            )
            await record_audit(db, "refresh_token_reuse_detected", replayed.user_id,
                               _get_real_ip(request))
            await db.commit()
            log_event(logger, "warning", "auth.refresh_reuse_detected",
                      user_id=replayed.user_id,
                      reason="revoked_token_replayed_all_sessions_revoked")
        else:
            log_event(logger, "warning", "auth.refresh_rejected",
                      reason="token_revoked_or_expired",
                      user_id=payload.get("sub"))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "invalid_refresh_token", "code": 401})

    user_result = await db.execute(select(User).where(User.id == stored.user_id))
    user = user_result.scalar_one_or_none()

    if not user or not user.is_active:
        log_event(logger, "warning", "auth.refresh_rejected",
                  user_id=stored.user_id, reason="user_not_found_or_inactive")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"error": "user_not_found", "code": 401})

    # Rotate: revoke old token, issue new one
    stored.is_revoked = True
    raw_refresh = create_refresh_token(user.id)
    db.add(_store_refresh_token(user, raw_refresh, request))
    await db.commit()

    log_event(logger, "info", "auth.refresh_done",
              user_id=user.id, old_token_id=stored.id)

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=raw_refresh,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, request: Request, db: AsyncSession = Depends(get_db)):
    token_hash = hash_token(body.refresh_token)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    stored = result.scalar_one_or_none()
    if stored:
        stored.is_revoked = True
        await record_audit(db, "logout", stored.user_id, _get_real_ip(request))
        await db.commit()
        log_event(logger, "info", "auth.logout_done",
                  user_id=stored.user_id, token_id=stored.id)
    else:
        # 204 is returned either way so the client can't probe for token
        # existence, but log the miss so we can spot odd patterns.
        log_event(logger, "info", "auth.logout_noop",
                  reason="token_not_found")


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    return current_user


_TERMS_VERSION = "v1.0"
_TERMS_EFFECTIVE_DATE = "2026-05-12"
_TERMS_URL = "/legal/terms-and-conditions"


@router.get("/terms")
async def get_terms():
    """Returns the current terms version — used at sign-up and in Settings."""
    return {
        "version": _TERMS_VERSION,
        "effective_date": _TERMS_EFFECTIVE_DATE,
        "url": _TERMS_URL,
    }
