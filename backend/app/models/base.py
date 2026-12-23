"""Mixin kolom standar (UUID v4, Node Prefix/Origin, Sync metadata, Timestamps) & tipe portabel."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, JSON, Numeric, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.models.enums import NodeOrigin, SyncStatus

# Tipe portabel: JSONB di PostgreSQL 16, JSON standar di SQLite pengujian
JSONBType = JSON().with_variant(JSONB(), "postgresql")
MoneyType = Numeric(15, 2)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def default_node_origin() -> NodeOrigin:
    return NodeOrigin(settings.NODE_ORIGIN)


def enum_column(enum_cls: type[Enum], *, length: int = 32) -> SAEnum:
    """Bangun kolom enum berbasis VARCHAR + validasi string agar sinkron dengan schema.sql."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        validate_strings=True,
        create_constraint=False,
        values_callable=lambda obj: [member.value for member in obj],
    )


class UUIDPrimaryKeyMixin:
    """Primary key UUID v4 untuk mencegah tabrakan ID antar PC Server & Mini Gateway."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class SyncMetadataMixin:
    """Metadata sinkronisasi 2-arah idempoten (PC Server <-> Mini Gateway)."""

    node_origin: Mapped[NodeOrigin] = mapped_column(
        enum_column(NodeOrigin, length=10),
        nullable=False,
        default=default_node_origin,
        server_default="PC",
        index=True,
    )
    sync_status: Mapped[SyncStatus] = mapped_column(
        enum_column(SyncStatus, length=16),
        nullable=False,
        default=SyncStatus.PENDING,
        server_default="PENDING",
        index=True,
    )
    synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        index=True,
    )


class SyncableEntityMixin(UUIDPrimaryKeyMixin, SyncMetadataMixin, TimestampMixin):
    """Mixin lengkap untuk tabel master & transaksi yang ikut sinkronisasi 2-arah."""


class AppendOnlySyncMixin(UUIDPrimaryKeyMixin, SyncMetadataMixin, CreatedAtMixin):
    """Mixin untuk tabel append-only / immutable (audit_logs, stock_movements)."""
