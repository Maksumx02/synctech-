"""Router Internal Sync (/api/internal/sync/*) terproteksi X-Sync-Token (Blueprint Sec 7.2)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import verify_sync_token
from app.core.database import get_db
from app.schemas.sync import (
    SyncApplyRequest,
    SyncApplyResponse,
    SyncDeltaResponse,
    SyncLastTimestampResponse,
    SyncMarkSyncedRequest,
    SyncPendingResponse,
)
from app.services.sync_service import InternalSyncService

router = APIRouter(
    prefix="/api/internal/sync",
    tags=["Internal Sync"],
    dependencies=[Depends(verify_sync_token)],
)


@router.get("/pending", response_model=SyncPendingResponse)
def get_pending(db: Session = Depends(get_db)) -> SyncPendingResponse:
    return InternalSyncService(db).get_pending_records()


@router.post("/apply", response_model=SyncApplyResponse)
def apply_sync(payload: SyncApplyRequest, db: Session = Depends(get_db)) -> SyncApplyResponse:
    result = InternalSyncService(db).apply_records(payload.records)
    db.commit()
    return result


@router.post("/mark-synced")
def mark_synced(payload: SyncMarkSyncedRequest, db: Session = Depends(get_db)) -> dict[str, int]:
    count = InternalSyncService(db).mark_synced(payload.ids)
    db.commit()
    return {"marked": count}


@router.get("/last-timestamp", response_model=SyncLastTimestampResponse)
def get_last_timestamp(db: Session = Depends(get_db)) -> SyncLastTimestampResponse:
    return SyncLastTimestampResponse(timestamp=InternalSyncService(db).get_last_timestamp())


@router.get("/delta", response_model=SyncDeltaResponse)
def get_delta(
    since: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SyncDeltaResponse:
    return InternalSyncService(db).get_delta_since(since)
