"""AuditService — pencatatan Immutable Audit Log append-only."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, NodeOrigin, SyncStatus, User


class AuditService:
    """Mencatat setiap aksi krusial (void, retur, interupsi, approval, perubahan CoA)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self,
        *,
        actor: User | None,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None = None,
        reason: str | None = None,
        before_data: dict[str, Any] | None = None,
        after_data: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_id=actor.id if actor else None,
            actor_role=actor.role.value if actor else "SYSTEM",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            reason=reason,
            before_data=before_data,
            after_data=after_data,
            ip_address=ip_address,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(entry)
        self.db.flush()
        return entry
