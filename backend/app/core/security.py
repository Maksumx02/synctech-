"""SecurityManager: Argon2id hashing (password & PIN 4-6 digit), token QR, dan JWT."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings

_PIN_PATTERN = re.compile(r"^\d{4,6}$")


class SecurityManager:
    """Mengelola autentikasi & kriptografi ringan ramah Mini Gateway (RAM 4 GB)."""

    def __init__(
        self,
        *,
        secret_key: str | None = None,
        algorithm: str | None = None,
        access_token_expire_minutes: int | None = None,
    ) -> None:
        # Parameter Argon2id seimbang: kuat secara kriptografis & hemat RAM (~19 MiB)
        self._hasher = PasswordHasher(
            time_cost=2,
            memory_cost=19456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
        )
        self._secret_key = secret_key or settings.JWT_SECRET_KEY
        self._algorithm = algorithm or settings.JWT_ALGORITHM
        self._expire_minutes = (
            access_token_expire_minutes
            if access_token_expire_minutes is not None
            else settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
        )

    def hash_password(self, plain_password: str) -> str:
        """Hash password akun menggunakan Argon2id."""
        if not plain_password or len(plain_password) < 6:
            raise ValueError("Password minimal 6 karakter.")
        return self._hasher.hash(plain_password)

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Verifikasi password terhadap hash Argon2id."""
        if not plain_password or not password_hash:
            return False
        try:
            return self._hasher.verify(password_hash, plain_password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, hashed_value: str) -> bool:
        """Deteksi apakah hash perlu diperbarui ke parameter terbaru."""
        return self._hasher.check_needs_rehash(hashed_value)

    @staticmethod
    def validate_pin_format(pin: str) -> str:
        """Validasi PIN workstation bersama: wajib 4–6 digit angka."""
        if not isinstance(pin, str) or not _PIN_PATTERN.fullmatch(pin):
            raise ValueError("PIN wajib berupa 4 sampai 6 digit angka.")
        return pin

    def hash_pin(self, pin: str) -> str:
        """Hash PIN 4–6 digit menggunakan Argon2id (wajib untuk login scan QR kartu)."""
        self.validate_pin_format(pin)
        return self._hasher.hash(pin)

    def verify_pin(self, pin: str, pin_hash: str) -> bool:
        """Verifikasi PIN 4–6 digit terhadap hash Argon2id."""
        if not isinstance(pin, str) or not _PIN_PATTERN.fullmatch(pin) or not pin_hash:
            return False
        try:
            return self._hasher.verify(pin_hash, pin)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    @staticmethod
    def generate_secure_token(nbytes: int = 24) -> str:
        """Hasilkan token URL-safe acak kriptografis (non-berurutan) untuk QR publik/kartu."""
        return secrets.token_urlsafe(nbytes)

    def create_access_token(
        self,
        subject: str,
        *,
        role: str,
        extra_claims: dict[str, Any] | None = None,
        expires_delta: timedelta | None = None,
    ) -> str:
        """Terbitkan JWT access token berisi subject (user UUID) & role RBAC."""
        now = datetime.now(timezone.utc)
        expire = now + (expires_delta or timedelta(minutes=self._expire_minutes))
        payload: dict[str, Any] = {
            "sub": str(subject),
            "role": str(role),
            "iat": int(now.timestamp()),
            "exp": int(expire.timestamp()),
        }
        if extra_claims:
            payload.update(extra_claims)
        return jwt.encode(payload, self._secret_key, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> dict[str, Any]:
        """Decode & validasi JWT access token (raise jwt.PyJWTError jika tidak valid/kedaluwarsa)."""
        return jwt.decode(token, self._secret_key, algorithms=[self._algorithm])


security_manager = SecurityManager()
