"""Router Manajemen User (dikunci eksklusif untuk Owner)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.database import get_db
from app.core.rbac import OWNER_ONLY
from app.core.security import security_manager
from app.models import NodeOrigin, SyncStatus, User
from app.schemas.auth import UserCreateRequest, UserResponse, UserUpdateRequest
from app.services.audit_service import AuditService
from app.services.exceptions import ConflictError, NotFoundError

router = APIRouter(prefix="/api/users", tags=["Users (Owner Only)"])


@router.get("", response_model=list[UserResponse])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> list[UserResponse]:
    rows = db.scalars(select(User).order_by(User.created_at.asc())).all()
    return [UserResponse.model_validate(u) for u in rows]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*OWNER_ONLY)),
) -> UserResponse:
    if db.scalar(select(User).where(User.username == payload.username)) is not None:
        raise ConflictError(f"Username '{payload.username}' sudah terdaftar.")
    resolved_card = (
        payload.qr_card_token.strip()
        if payload.qr_card_token and payload.qr_card_token.strip()
        else security_manager.generate_secure_token(18)
    )
    if db.scalar(select(User).where(User.qr_card_token == resolved_card)) is not None:
        raise ConflictError(f"ID Kartu '{resolved_card}' sudah digunakan.")
    user = User(
        username=payload.username,
        full_name=payload.full_name,
        role=payload.role,
        password_hash=security_manager.hash_password(payload.password),
        qr_card_token=resolved_card,
        pin_hash=security_manager.hash_pin(payload.pin),
        telegram_chat_id=payload.telegram_chat_id,
        is_active=True,
        node_origin=NodeOrigin(settings.NODE_ORIGIN),
        sync_status=SyncStatus.PENDING,
    )
    db.add(user)
    db.flush()
    AuditService(db).log(
        actor=owner,
        action="USER_CREATED",
        entity_type="users",
        entity_id=user.id,
        after_data={"username": user.username, "role": user.role.value},
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*OWNER_ONLY)),
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Pengguna tidak ditemukan.")
    before = {"role": user.role.value, "is_active": user.is_active}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.password is not None:
        user.password_hash = security_manager.hash_password(payload.password)
    if payload.pin is not None:
        user.pin_hash = security_manager.hash_pin(payload.pin)
    if payload.telegram_chat_id is not None:
        user.telegram_chat_id = payload.telegram_chat_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.regenerate_qr_card_token:
        user.qr_card_token = security_manager.generate_secure_token(18)
    user.sync_status = SyncStatus.PENDING
    db.flush()
    AuditService(db).log(
        actor=owner,
        action="USER_UPDATED",
        entity_type="users",
        entity_id=user.id,
        before_data=before,
        after_data={"role": user.role.value, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
