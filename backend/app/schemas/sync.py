"""Pydantic v2 schemas untuk endpoint sinkronisasi internal PC Server <-> Mini Gateway."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SyncRecordEnvelope(BaseModel):
    table: str
    id: str
    data: dict[str, Any]


class SyncPendingResponse(BaseModel):
    records: list[SyncRecordEnvelope] = Field(default_factory=list)
    record_ids: list[str] = Field(default_factory=list)


class SyncApplyRequest(BaseModel):
    records: list[SyncRecordEnvelope] = Field(default_factory=list)
    record_ids: list[str] = Field(default_factory=list)


class SyncApplyResponse(BaseModel):
    applied: int
    skipped: int
    errors: list[str] = Field(default_factory=list)


class SyncMarkSyncedRequest(BaseModel):
    ids: list[str] = Field(default_factory=list)


class SyncLastTimestampResponse(BaseModel):
    timestamp: datetime | None = None


class SyncDeltaResponse(BaseModel):
    records: list[SyncRecordEnvelope] = Field(default_factory=list)
    record_ids: list[str] = Field(default_factory=list)
    latest_timestamp: datetime | None = None
