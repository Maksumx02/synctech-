"""Pydantic v2 schemas untuk autentikasi (Password, QR Kartu + PIN 4-6 digit) & manajemen user."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import UserRole


def _validate_pin_digits(value: str) -> str:
    cleaned = value.strip()
    if not cleaned.isdigit() or not (4 <= len(cleaned) <= 6):
        raise ValueError("PIN wajib berupa 4 sampai 6 digit angka.")
    return cleaned


class PasswordLoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class QRLookupRequest(BaseModel):
    """Tahap 1 login workstation bersama: scan QR kartu hanya mengidentifikasi akun."""

    qr_card_token: str = Field(min_length=6, max_length=96)


class QRLookupResponse(BaseModel):
    """Tidak mengembalikan JWT; wajib dilanjutkan dengan input PIN 4-6 digit."""

    user_id: uuid.UUID
    username: str
    full_name: str
    role: UserRole
    requires_pin: bool = True


class QRPinLoginRequest(BaseModel):
    """Tahap 2 login workstation bersama: verifikasi PIN 4-6 digit."""

    qr_card_token: str = Field(min_length=6, max_length=96)
    pin: str = Field(min_length=4, max_length=6)

    @field_validator("pin")
    @classmethod
    def check_pin(cls, value: str) -> str:
        return _validate_pin_digits(value)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    full_name: str
    role: UserRole
    telegram_chat_id: str | None = None
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AuditSwitchRoleRequest(BaseModel):
    """Switch akun riil per role khusus mode AUDIT_PRELAUNCH=true."""

    role: UserRole


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=120)
    role: UserRole
    password: str = Field(min_length=6, max_length=128)
    pin: str = Field(min_length=4, max_length=6)
    telegram_chat_id: str | None = Field(default=None, max_length=64)
    qr_card_token: str | None = Field(default=None, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned or " " in cleaned:
            raise ValueError("Username tidak boleh mengandung spasi.")
        return cleaned

    @field_validator("pin")
    @classmethod
    def check_pin(cls, value: str) -> str:
        return _validate_pin_digits(value)


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)
    pin: str | None = Field(default=None, min_length=4, max_length=6)
    telegram_chat_id: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    regenerate_qr_card_token: bool = False

    @field_validator("pin")
    @classmethod
    def check_pin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_pin_digits(value)
