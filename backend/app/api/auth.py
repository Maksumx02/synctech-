"""Router Autentikasi: Password login & 2-step QR Kartu + PIN 4-6 digit (workstation bersama)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import security_manager
from app.models import User
from app.schemas.auth import (
    AuditSwitchRoleRequest,
    PasswordLoginRequest,
    QRLookupRequest,
    QRLookupResponse,
    QRPinLoginRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse)
def login_with_password(payload: PasswordLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.username == payload.username.strip().lower()))
    if user is None or not user.is_active or not security_manager.verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah.",
        )
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token = security_manager.create_access_token(str(user.id), role=user.role.value)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/qr-lookup", response_model=QRLookupResponse)
def qr_card_lookup(payload: QRLookupRequest, db: Session = Depends(get_db)) -> QRLookupResponse:
    """Tahap 1: Scan QR kartu hanya mengisi identitas akun (TIDAK menerbitkan JWT)."""
    user = db.scalar(select(User).where(User.qr_card_token == payload.qr_card_token.strip()))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kartu QR akun tidak ditemukan atau nonaktif.",
        )
    return QRLookupResponse(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        requires_pin=True,
    )


@router.post("/qr-pin-login", response_model=TokenResponse)
def qr_pin_login(payload: QRPinLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Tahap 2: Wajib verifikasi PIN 4–6 digit setelah scan QR kartu."""
    user = db.scalar(select(User).where(User.qr_card_token == payload.qr_card_token.strip()))
    if user is None or not user.is_active or not security_manager.verify_pin(payload.pin, user.pin_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="QR kartu atau PIN 4–6 digit tidak valid.",
        )
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token = security_manager.create_access_token(str(user.id), role=user.role.value)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post("/audit-switch-role", response_model=TokenResponse)
def audit_switch_role(
    payload: AuditSwitchRoleRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> TokenResponse:
    """Berpindah ke akun riil sesuai role hanya saat AUDIT_PRELAUNCH=true di .env."""
    if not settings.AUDIT_PRELAUNCH:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Switch role cepat hanya tersedia saat AUDIT_PRELAUNCH=true.",
        )
    target = db.scalar(
        select(User)
        .where(User.role == payload.role, User.is_active.is_(True))
        .order_by(User.created_at.asc())
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tidak ditemukan akun aktif dengan role {payload.role.value}.",
        )
    token = security_manager.create_access_token(str(target.id), role=target.role.value)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(target))
