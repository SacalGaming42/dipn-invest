import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, computed_field, field_validator

_PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")


class UpdateProfileRequest(BaseModel):
    full_name: str | None = None
    language: str | None = None
    dark_mode: bool | None = None
    phone: str | None = None
    birth_date: date | None = None
    gender: Literal["male", "female", "other"] | None = None

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str | None) -> str | None:
        if v is not None and v not in ("ro", "en"):
            raise ValueError("language must be 'ro' or 'en'")
        return v

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str | None) -> str | None:
        if v is not None and len(v.strip()) == 0:
            raise ValueError("full_name cannot be empty")
        return v.strip() if v else v

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None and not _PHONE_RE.match(v):
            raise ValueError("phone must be a valid number (7–15 digits, optional leading +)")
        return v

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, v: date | None) -> date | None:
        if v is not None:
            today = date.today()
            age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
            if age < 18:
                raise ValueError("must be at least 18 years old")
            if v.year < 1900:
                raise ValueError("birth_date out of range")
        return v


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("new_password must be at least 8 characters")
        return v


class DeleteAccountRequest(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None


class RecoverAccountRequest(BaseModel):
    token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("new_password must be at least 8 characters")
        return v


class VerifyEmailRequest(BaseModel):
    token: str


class ChangeEmailRequest(BaseModel):
    new_email: EmailStr
    password: str


def _parse_user_agent(ua: str) -> str:
    if "iPhone" in ua:
        return "iPhone · Safari"
    if "Android" in ua and "Mobile" in ua:
        return "Android · Chrome"
    browser = "Edge"    if "Edg/" in ua else \
              "Chrome"  if "Chrome" in ua and "Chromium" not in ua and "Edg/" not in ua else \
              "Firefox" if "Firefox" in ua else \
              "Safari"  if "Safari" in ua else "Browser"
    if "Macintosh" in ua:
        return f"Mac · {browser}"
    if "Windows" in ua:
        return f"Windows · {browser}"
    if "Linux" in ua:
        return f"Linux · {browser}"
    return "Desktop Browser"


class SessionResponse(BaseModel):
    id: int
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime

    @computed_field
    @property
    def device_name(self) -> str | None:
        if not self.user_agent:
            return None
        return _parse_user_agent(self.user_agent)

    model_config = {"from_attributes": True}
