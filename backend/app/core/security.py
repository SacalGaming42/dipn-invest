import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def _create_token(data: dict, expires_delta: timedelta) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + expires_delta
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: int) -> str:
    return _create_token(
        {"sub": str(user_id), "type": "access"},
        timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


_MFA_PENDING_TOKEN_EXPIRE_MINUTES = 5


def create_mfa_pending_token(user_id: int) -> str:
    """Scoped pre-auth token returned by /login when MFA is required.

    Deliberately NOT type="access": until the TOTP step passes, the holder
    must not be able to call any authenticated endpoint. Only /login/mfa
    accepts this type.
    """
    return _create_token(
        {"sub": str(user_id), "type": "mfa_pending"},
        timedelta(minutes=_MFA_PENDING_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: int) -> str:
    return _create_token(
        {"sub": str(user_id), "type": "refresh", "jti": secrets.token_hex(16)},
        timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return {}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


_EMAIL_VERIFY_TOKEN_EXPIRE_HOURS = 24
_EMAIL_CHANGE_TOKEN_EXPIRE_HOURS = 2


def create_email_verify_token(user_id: int) -> str:
    return _create_token(
        {"sub": str(user_id), "type": "email_verify"},
        timedelta(hours=_EMAIL_VERIFY_TOKEN_EXPIRE_HOURS),
    )


def create_email_change_token(user_id: int, new_email: str) -> str:
    return _create_token(
        {"sub": str(user_id), "type": "email_change", "new_email": new_email},
        timedelta(hours=_EMAIL_CHANGE_TOKEN_EXPIRE_HOURS),
    )


_ACCOUNT_RECOVERY_TOKEN_EXPIRE_DAYS = 30


def create_account_recovery_token(user_id: int) -> str:
    return _create_token(
        {"sub": str(user_id), "type": "account_recovery"},
        timedelta(days=_ACCOUNT_RECOVERY_TOKEN_EXPIRE_DAYS),
    )
