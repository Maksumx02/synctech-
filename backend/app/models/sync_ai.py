"""Model ORM Pendukung Infrastruktur: Sync Watermarks & Local AI Response Cache."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, enum_column
from app.models.enums import AIProvider, NodeOrigin


class SyncWatermark(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Penanda posisi sinkronisasi terakhir per node peer (PC Server <-> Mini Gateway)."""

    __tablename__ = "sync_watermarks"
    __table_args__ = (
        CheckConstraint("peer_node IN ('PC', 'GW')", name="valid_peer_node"),
        CheckConstraint("last_status IN ('IDLE', 'OK', 'ERROR')", name="valid_sync_watermark_status"),
    )

    peer_node: Mapped[NodeOrigin] = mapped_column(
        enum_column(NodeOrigin, length=10),
        unique=True,
        nullable=False,
        index=True,
    )
    last_synced_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_push_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_pull_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(16), nullable=False, default="IDLE", server_default="IDLE")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AIResponseCache(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Cache lokal respons AI (menghemat kuota Gemini & menjaga latensi rendah)."""

    __tablename__ = "ai_response_caches"
    __table_args__ = (
        CheckConstraint("ai_provider IN ('OLLAMA', 'GEMINI')", name="valid_ai_provider"),
        CheckConstraint("hit_count >= 0", name="non_negative_hit_count"),
    )

    prompt_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ai_provider: Mapped[AIProvider] = mapped_column(
        enum_column(AIProvider, length=16),
        nullable=False,
        index=True,
    )
    task_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    sanitized_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
