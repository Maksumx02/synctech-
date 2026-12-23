"""InternalSyncService — sinkronisasi 2-arah idempoten parent-before-child (PC <-> Gateway)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import Date, DateTime, Numeric, Uuid, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    CategoryParameterDefinition,
    ChartOfAccount,
    Customer,
    CustomerDevice,
    DailyClosingLog,
    DownPaymentNote,
    Item,
    JournalEntry,
    JournalLine,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    PaymentSplit,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseOrder,
    PurchaseOrderItem,
    RecurringExpenseSchedule,
    SalesInvoice,
    SalesInvoiceItem,
    ServiceTicket,
    SparepartUnitQR,
    StockMovement,
    StockOpname,
    StockOpnameLine,
    Supplier,
    SyncStatus,
    TicketPartRequest,
    TicketPartUsage,
    TicketStatusHistory,
    User,
)
from app.schemas.sync import SyncApplyResponse, SyncDeltaResponse, SyncPendingResponse, SyncRecordEnvelope

# Urutan sinkronisasi ketat parent-before-child untuk menjaga referential integrity
SYNC_MODEL_ORDER: list[tuple[str, type]] = [
    ("users", User),
    ("master_brands", MasterBrand),
    ("master_device_types", MasterDeviceType),
    ("master_categories", MasterCategory),
    ("category_parameter_definitions", CategoryParameterDefinition),
    ("customers", Customer),
    ("suppliers", Supplier),
    ("chart_of_accounts", ChartOfAccount),
    ("items", Item),
    ("customer_devices", CustomerDevice),
    ("service_tickets", ServiceTicket),
    ("ticket_status_histories", TicketStatusHistory),
    ("purchase_orders", PurchaseOrder),
    ("purchase_order_items", PurchaseOrderItem),
    ("journal_entries", JournalEntry),
    ("journal_lines", JournalLine),
    ("purchase_invoices", PurchaseInvoice),
    ("purchase_invoice_items", PurchaseInvoiceItem),
    ("sparepart_unit_qrs", SparepartUnitQR),
    ("ticket_part_requests", TicketPartRequest),
    ("ticket_part_usages", TicketPartUsage),
    ("stock_movements", StockMovement),
    ("stock_opnames", StockOpname),
    ("stock_opname_lines", StockOpnameLine),
    ("sales_invoices", SalesInvoice),
    ("sales_invoice_items", SalesInvoiceItem),
    ("down_payment_notes", DownPaymentNote),
    ("payment_splits", PaymentSplit),
    ("recurring_expense_schedules", RecurringExpenseSchedule),
    ("daily_closing_logs", DailyClosingLog),
    ("audit_logs", AuditLog),
]

MODEL_MAP: dict[str, type] = dict(SYNC_MODEL_ORDER)
APPEND_ONLY_TABLES: frozenset[str] = frozenset({"audit_logs", "stock_movements", "ticket_status_histories"})


class InternalSyncService:
    """Mengelola payload sinkronisasi untuk daemon sync_worker.py (interval 15 detik)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _serialize_value(value: Any) -> Any:
        if isinstance(value, uuid.UUID):
            return str(value)
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, Enum):
            return value.value
        return value

    def _serialize_row(self, table_name: str, obj: Any) -> SyncRecordEnvelope:
        data: dict[str, Any] = {}
        for col in obj.__table__.columns:
            data[col.name] = self._serialize_value(getattr(obj, col.name))
        return SyncRecordEnvelope(table=table_name, id=str(obj.id), data=data)

    @staticmethod
    def _deserialize_value(col: Any, value: Any) -> Any:
        if value is None:
            return None
        col_type = col.type
        if isinstance(col_type, Uuid):
            return uuid.UUID(str(value))
        if isinstance(col_type, DateTime):
            return datetime.fromisoformat(str(value))
        if isinstance(col_type, Date):
            return date.fromisoformat(str(value))
        if isinstance(col_type, Numeric):
            return Decimal(str(value))
        return value

    def get_pending_records(self, limit_per_table: int = 200) -> SyncPendingResponse:
        records: list[SyncRecordEnvelope] = []
        record_ids: list[str] = []
        for table_name, model in SYNC_MODEL_ORDER:
            rows = self.db.scalars(
                select(model)
                .where(model.sync_status == SyncStatus.PENDING)
                .limit(limit_per_table)
            ).all()
            for row in rows:
                env = self._serialize_row(table_name, row)
                records.append(env)
                record_ids.append(f"{table_name}:{env.id}")
        return SyncPendingResponse(records=records, record_ids=record_ids)

    def apply_records(self, records: list[SyncRecordEnvelope]) -> SyncApplyResponse:
        applied = 0
        skipped = 0
        errors: list[str] = []
        now = datetime.now(timezone.utc)

        for env in records:
            model = MODEL_MAP.get(env.table)
            if model is None:
                errors.append(f"Tabel tidak dikenal: {env.table}")
                continue
            try:
                pk = uuid.UUID(env.id)
                existing = self.db.get(model, pk)
                if existing is not None and env.table in APPEND_ONLY_TABLES:
                    skipped += 1
                    continue

                kwargs: dict[str, Any] = {}
                for col in model.__table__.columns:
                    if col.name in env.data:
                        kwargs[col.name] = self._deserialize_value(col, env.data[col.name])
                kwargs["sync_status"] = SyncStatus.SYNCED
                kwargs["synced_at"] = now

                if existing is None:
                    self.db.add(model(**kwargs))
                else:
                    for key, val in kwargs.items():
                        if key == "id":
                            continue
                        setattr(existing, key, val)
                self.db.flush()
                applied += 1
            except Exception as exc:  # pragma: no cover - safety net per record
                errors.append(f"{env.table}:{env.id} -> {exc}")

        return SyncApplyResponse(applied=applied, skipped=skipped, errors=errors)

    def mark_synced(self, ids: list[str]) -> int:
        now = datetime.now(timezone.utc)
        marked = 0
        for item in ids:
            if ":" not in item:
                continue
            table_name, raw_id = item.split(":", 1)
            model = MODEL_MAP.get(table_name)
            if model is None:
                continue
            try:
                row = self.db.get(model, uuid.UUID(raw_id))
            except ValueError:
                continue
            if row is not None and row.sync_status != SyncStatus.SYNCED:
                row.sync_status = SyncStatus.SYNCED
                row.synced_at = now
                marked += 1
        self.db.flush()
        return marked

    def get_last_timestamp(self) -> datetime | None:
        latest: datetime | None = None
        for _, model in SYNC_MODEL_ORDER:
            col = getattr(model, "updated_at", None) or model.created_at
            ts = self.db.scalar(select(col).order_by(col.desc()).limit(1))
            if ts is not None:
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if latest is None or ts > latest:
                    latest = ts
        return latest

    def get_delta_since(self, since: datetime | None, limit_per_table: int = 200) -> SyncDeltaResponse:
        records: list[SyncRecordEnvelope] = []
        record_ids: list[str] = []
        latest: datetime | None = None
        for table_name, model in SYNC_MODEL_ORDER:
            col = getattr(model, "updated_at", None) or model.created_at
            stmt = select(model).order_by(col.asc()).limit(limit_per_table)
            if since is not None:
                stmt = stmt.where(col > since)
            rows = self.db.scalars(stmt).all()
            for row in rows:
                env = self._serialize_row(table_name, row)
                records.append(env)
                record_ids.append(f"{table_name}:{env.id}")
                ts = getattr(row, "updated_at", None) or row.created_at
                if ts is not None:
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    if latest is None or ts > latest:
                        latest = ts
        return SyncDeltaResponse(records=records, record_ids=record_ids, latest_timestamp=latest)
