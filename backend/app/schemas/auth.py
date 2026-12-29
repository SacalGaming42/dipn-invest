from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    account_type: Literal["individual", "company", "agency"] = "individual"
    terms_accepted: bool

    @field_validator("account_type")
    @classmethod
    def account_type_paused(cls, v: str) -> str:
        # Scope decision 2026-05-12: only persoane fizice for now. The DB enum
        # includes "company" and "agency" so the schema is extensible, but the
        # API rejects them at the boundary — defense in depth against anyone
        # bypassing the UI (which doesn't expose a selector either).
        if v != "individual":
            raise ValueError(
                "Conturile pentru companii si agentii sunt in curs de implementare"
            )
        return v

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Parola trebuie sa aiba minim 8 caractere")
        return v

    @field_validator("full_name")
    @classmethod
    def full_name_required(cls, v: str) -> str:
        stripped = (v or "").strip()
        if len(stripped) < 2:
            raise ValueError("Numele complet este obligatoriu (minim 2 caractere)")
        return stripped

    @field_validator("terms_accepted", mode="before")
    @classmethod
    def must_accept_terms(cls, v: object) -> bool:
        if not v:
            raise ValueError("Trebuie sa accepti termenii si conditiile")
        return bool(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class MFALoginRequest(BaseModel):
    temp_token: str
    totp_code: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class MFARequiredResponse(BaseModel):
    mfa_required: bool = True
    temp_token: str


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str | None
    role: str
    account_type: str
    kyc_status: str
    subscription_tier: str
    mfa_enabled: bool
    language: str
    dark_mode: bool
    email_verified: bool
    terms_accepted: bool
    terms_accepted_at: datetime | None
    created_at: datetime
    # Extended profile (#264)
    phone: str | None = None
    birth_date: date | None = None
    gender: str | None = None
    profile_photo_url: str | None = None

    model_config = {"from_attributes": True}


class MFASetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class MFAVerifyRequest(BaseModel):
    totp_code: str


class MFADisableRequest(BaseModel):
    password: str
    totp_code: str
