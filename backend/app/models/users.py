"""Model ORM Akun Pengguna RBAC (QR Kartu + PIN 4-6 digit) & Immutable Audit Log."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import (
    AppendOnlySyncMixin,
    JSONBType,
    SyncableEntityMixin,
    enum_column,
)
from app.models.enums import UserRole


class User(SyncableEntityMixin, Base):
    """Akun staf dengan role RBAC dan kredensial ganda (Password + QR Kartu + PIN 4-6 digit)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('TEKNISI', 'ADMIN_KASIR', 'SPV', 'MANAGER', 'OWNER')",
            name="valid_user_role",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        enum_column(UserRole, length=20),
        nullable=False,
        index=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Token QR kartu fisik (hanya mengisi identitas; wajib diikuti PIN 4-6 digit)
    qr_card_token: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    pin_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="actor",
        foreign_keys="AuditLog.actor_id",
        lazy="select",
    )


class AuditLog(AppendOnlySyncMixin, Base):
    """Log audit immutable: mencatat setiap perubahan krusial, void, retur, & interupsi."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('TEKNISI', 'ADMIN_KASIR', 'SPV', 'MANAGER', 'OWNER', 'SYSTEM')",
            name="valid_actor_role",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Relationships
    actor: Mapped["User | None"] = relationship(
        "User",
        back_populates="audit_logs",
        foreign_keys=[actor_id],
        lazy="joined",
    )
