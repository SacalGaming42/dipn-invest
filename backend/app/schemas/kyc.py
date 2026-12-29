import re
from datetime import date, datetime

from pydantic import BaseModel, field_validator

COUNTY_CODES = [
    "AB", "AR", "AG", "BC", "BH", "BN", "BT", "BV", "BR", "BZ",
    "CS", "CL", "CJ", "CT", "CV", "DB", "DJ", "GL", "GR", "GJ",
    "HR", "HD", "IL", "IS", "IF", "MM", "MH", "MS", "NT", "OT",
    "PH", "SM", "SJ", "SB", "SV", "TR", "TM", "TL", "VS", "VL",
    "VN", "B",
]

_CNP_RE = re.compile(r"^[1-9]\d{12}$")
_CNP_KEY = [2, 7, 9, 1, 4, 6, 3, 5, 8, 2, 7, 9]


class KYCStatusResponse(BaseModel):
    kyc_status: str
    submitted_at: datetime | None
    reviewed_at: datetime | None
    rejection_reason: str | None

    model_config = {"from_attributes": True}


class KYCAdminReviewRequest(BaseModel):
    action: str  # "approve" or "reject"
    rejection_reason: str | None = None


class KYCDocumentResponse(BaseModel):
    id: int
    document_type: str
    original_filename: str
    submitted_at: datetime

    model_config = {"from_attributes": True}


class KYCProfileRequest(BaseModel):
    cnp: str
    birth_date: date
    county: str

    @field_validator("cnp")
    @classmethod
    def validate_cnp(cls, v: str) -> str:
        if not _CNP_RE.match(v):
            raise ValueError(
                "CNP invalid: trebuie sa aiba exact 13 cifre si sa inceapa cu o cifra nenula"
            )
        digits = [int(c) for c in v]
        total = sum(d * k for d, k in zip(digits[:12], _CNP_KEY))
        remainder = total % 11
        expected = 1 if remainder == 10 else remainder
        if digits[12] != expected:
            raise ValueError("CNP invalid: cifra de control nu corespunde")
        return v

    @field_validator("county")
    @classmethod
    def validate_county(cls, v: str) -> str:
        if v not in COUNTY_CODES:
            raise ValueError(
                f"Judet invalid. Valori acceptate: {', '.join(COUNTY_CODES)}"
            )
        return v


class KYCProfileResponse(BaseModel):
    cnp_masked: str
    birth_date: date
    county: str
    submitted_at: datetime
    updated_at: datetime
