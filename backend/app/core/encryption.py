from cryptography.fernet import Fernet
from sqlalchemy import LargeBinary
from sqlalchemy.types import TypeDecorator

from app.core.config import settings


def _fernet() -> Fernet:
    return Fernet(settings.KYC_ENCRYPTION_KEY.encode())


class EncryptedString(TypeDecorator):
    """Stores a str as Fernet-encrypted bytes in a LargeBinary column."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect) -> bytes | None:
        if value is None:
            return None
        return _fernet().encrypt(value.encode())

    def process_result_value(self, value: bytes | None, dialect) -> str | None:
        if value is None:
            return None
        return _fernet().decrypt(value).decode()
