import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.limiter import limiter
from app.core.security import verify_password
from app.models.users import User
from app.schemas.auth import MFADisableRequest, MFASetupResponse, MFAVerifyRequest

router = APIRouter(prefix="/mfa", tags=["mfa"])


@router.post("/setup", response_model=MFASetupResponse)
@limiter.limit(settings.AUTH_MFA_SETUP_RATE_LIMIT)
async def setup_mfa(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "mfa_already_enabled", "code": 409},
        )

    secret = pyotp.random_base32()
    current_user.mfa_secret = secret
    await db.commit()

    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=current_user.email, issuer_name="DIPN Invest")

    return MFASetupResponse(secret=secret, otpauth_uri=uri)


@router.post("/verify", status_code=status.HTTP_200_OK)
@limiter.limit(settings.AUTH_MFA_VERIFY_RATE_LIMIT)
async def verify_mfa(
    body: MFAVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "mfa_already_enabled", "code": 409},
        )

    if not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "mfa_setup_required", "code": 400},
        )

    totp = pyotp.TOTP(current_user.mfa_secret)
    if not totp.verify(body.totp_code, valid_window=1):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_totp", "code": 401},
        )

    current_user.mfa_enabled = True
    await db.commit()
    return {"message": "MFA activat cu succes"}


@router.post("/disable", status_code=status.HTTP_200_OK)
@limiter.limit(settings.AUTH_MFA_RATE_LIMIT)
async def disable_mfa(
    body: MFADisableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "mfa_not_enabled", "code": 409},
        )

    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_credentials", "code": 401},
        )

    totp = pyotp.TOTP(current_user.mfa_secret)
    if not totp.verify(body.totp_code, valid_window=1):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "invalid_totp", "code": 401},
        )

    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    await db.commit()
    return {"message": "MFA dezactivat"}
