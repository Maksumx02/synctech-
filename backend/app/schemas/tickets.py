"""Pydantic v2 schemas untuk Tiket Servis (SOP Gatekeeper Deterministik & Portal Publik Tersanitasi)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PartRequestStatus, PartUsageStatus, TicketStatus, TicketType


def _non_blank(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Kolom wajib tidak boleh kosong atau hanya spasi.")
    return cleaned


class TicketCreateRequest(BaseModel):
    """Penerimaan tiket baru oleh Admin/Kasir — tanpa memilih teknisi (masuk bursa terbuka)."""

    ticket_number: str | None = Field(default=None, max_length=48)
    customer_id: uuid.UUID
    device_id: uuid.UUID | None = None
    device_code: str | None = Field(default=None, max_length=48)
    device_type_id: uuid.UUID | None = None
    asset_label: str | None = Field(default=None, max_length=120)
    unit_left_at_shop: bool = True
    indent_part_name: str | None = Field(default=None, max_length=200)
    brand_id: uuid.UUID
    device_model: str = Field(min_length=1, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    accessories_included: str | None = None
    initial_complaint: str = Field(min_length=3)
    physical_condition_notes: str | None = None
    estimated_duration: str | None = Field(default=None, max_length=80)
    estimated_service_fee: Decimal = Field(default=Decimal("0.00"), ge=0)
    estimated_part_cost: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator("device_model", "initial_complaint")
    @classmethod
    def check_non_blank(cls, value: str) -> str:
        return _non_blank(value)


class TicketDiagnosisRequest(BaseModel):
    """SOP Gatekeeper (< 1 ms): 3 parameter motherboard wajib sebelum Running Test."""

    diagnosis_damage: str = Field(min_length=2)
    diagnosis_action: str = Field(min_length=2)
    diagnosis_ic_location: str = Field(min_length=1, max_length=120)
    diagnosis_notes: str | None = None
    estimated_service_fee: Decimal | None = Field(default=None, ge=0)
    estimated_part_cost: Decimal | None = Field(default=None, ge=0)

    @field_validator("diagnosis_damage", "diagnosis_action", "diagnosis_ic_location")
    @classmethod
    def check_non_blank(cls, value: str) -> str:
        return _non_blank(value)


class TicketFinishRequest(BaseModel):
    """Menyelesaikan tiket: normal dari RUNNING_TEST atau Interupsi Selesai (wajib alasan)."""

    is_interrupted: bool = False
    interruption_reason: str | None = None

    @field_validator("interruption_reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class TicketCancelRequest(BaseModel):
    reason: str = Field(min_length=3)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, value: str) -> str:
        return _non_blank(value)


class PartRequestCreateRequest(BaseModel):
    """Request part teknisi: parameter terkunci dipilih di sini (bukan di penerimaan unit)."""

    item_id: uuid.UUID | None = None
    category_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    series_spec: str = Field(min_length=1, max_length=160)
    locked_params: dict[str, str] = Field(default_factory=dict)
    quantity: int = Field(default=1, ge=1)
    estimated_sell_price: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator("series_spec")
    @classmethod
    def check_spec(cls, value: str) -> str:
        return _non_blank(value)


class PartRequestApproveRequest(BaseModel):
    supplier_id: uuid.UUID | None = None
    estimated_unit_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str | None = None


class PartRequestRejectRequest(BaseModel):
    reason: str = Field(min_length=3)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, value: str) -> str:
        return _non_blank(value)


class PartRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    requested_by_id: uuid.UUID
    item_id: uuid.UUID | None = None
    category_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    series_spec: str
    locked_params: dict[str, str]
    standardized_part_name: str
    quantity: int
    estimated_sell_price: Decimal
    status: PartRequestStatus
    customer_confirmed_at: datetime | None = None
    approved_by_id: uuid.UUID | None = None
    approved_at: datetime | None = None
    rejection_reason: str | None = None
    purchase_order_id: uuid.UUID | None = None
    created_at: datetime


class PartReserveRequest(BaseModel):
    qr_code: str | None = None
    item_id: uuid.UUID | None = None
    quantity: int = Field(default=1, ge=1)
    unit_sell_price: Decimal | None = Field(default=None, ge=0)
    warranty_days: int | None = None

    @field_validator("warranty_days")
    @classmethod
    def check_warranty(cls, value: int | None) -> int | None:
        if value is not None and value not in (0, 7, 30, 90):
            raise ValueError("Durasi garansi wajib 0, 7, 30, atau 90 hari.")
        return value


class PartUnreserveRequest(BaseModel):
    reason: str = Field(min_length=3)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, value: str) -> str:
        return _non_blank(value)


class TicketPartUsageResponse(BaseModel):
    """Response penuh (Kasir/SPV/Manager/Owner) termasuk snapshot HPP."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    item_id: uuid.UUID
    sparepart_unit_qr_id: uuid.UUID | None = None
    quantity: int
    unit_hpp_snapshot: Decimal
    unit_sell_price: Decimal
    warranty_days: int
    usage_status: PartUsageStatus
    reserved_by_id: uuid.UUID
    reserved_at: datetime
    unreserved_by_id: uuid.UUID | None = None
    unreserved_at: datetime | None = None
    unreserve_reason: str | None = None


class TicketPartUsageTechnicianResponse(BaseModel):
    """Isolasi RBAC: response pemakaian part untuk Teknisi TANPA HPP."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    item_id: uuid.UUID
    sparepart_unit_qr_id: uuid.UUID | None = None
    quantity: int
    unit_sell_price: Decimal
    warranty_days: int
    usage_status: PartUsageStatus
    reserved_at: datetime
    unreserved_at: datetime | None = None
    unreserve_reason: str | None = None


class WarrantyRMACreateRequest(BaseModel):
    parent_sales_invoice_id: uuid.UUID
    complaint: str = Field(min_length=3)
    physical_condition_notes: str | None = None

    @field_validator("complaint")
    @classmethod
    def check_complaint(cls, value: str) -> str:
        return _non_blank(value)


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_number: str
    public_qr_token: str
    unit_qr_code: str
    receipt_qr_code: str
    ticket_type: TicketType
    parent_sales_invoice_id: uuid.UUID | None = None
    is_under_warranty: bool
    customer_id: uuid.UUID
    received_by_id: uuid.UUID
    technician_id: uuid.UUID | None = None
    claimed_at: datetime | None = None
    device_id: uuid.UUID | None = None
    device_code: str | None = None
    device_type_id: uuid.UUID | None = None
    device_type_name: str | None = None
    asset_label: str | None = None
    unit_left_at_shop: bool = True
    brand_id: uuid.UUID
    device_model: str
    serial_number: str | None = None
    accessories_included: str | None = None
    initial_complaint: str
    physical_condition_notes: str | None = None
    status: TicketStatus
    diagnosis_damage: str | None = None
    diagnosis_action: str | None = None
    diagnosis_ic_location: str | None = None
    diagnosis_notes: str | None = None
    diagnosed_at: datetime | None = None
    estimated_duration: str | None = None
    estimated_due_at: datetime | None = None
    estimated_service_fee: Decimal
    estimated_part_cost: Decimal
    customer_confirmed_at: datetime | None = None
    running_test_started_at: datetime | None = None
    running_test_completed_at: datetime | None = None
    running_test_duration_minutes: int | None = None
    is_interrupted_finish: bool
    interruption_reason: str | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TicketTechnicianResponse(BaseModel):
    """Tampilan tiket untuk Teknisi (tanpa informasi finansial sensitif)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_number: str
    unit_qr_code: str
    ticket_type: TicketType
    is_under_warranty: bool
    device_id: uuid.UUID | None = None
    device_code: str | None = None
    device_type_id: uuid.UUID | None = None
    device_type_name: str | None = None
    asset_label: str | None = None
    unit_left_at_shop: bool = True
    brand_id: uuid.UUID
    device_model: str
    serial_number: str | None = None
    accessories_included: str | None = None
    initial_complaint: str
    physical_condition_notes: str | None = None
    status: TicketStatus
    technician_id: uuid.UUID | None = None
    claimed_at: datetime | None = None
    diagnosis_damage: str | None = None
    diagnosis_action: str | None = None
    diagnosis_ic_location: str | None = None
    diagnosis_notes: str | None = None
    diagnosed_at: datetime | None = None
    estimated_duration: str | None = None
    estimated_due_at: datetime | None = None
    running_test_started_at: datetime | None = None
    running_test_completed_at: datetime | None = None
    running_test_duration_minutes: int | None = None
    is_interrupted_finish: bool
    interruption_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class TicketApprovePartResponse(BaseModel):
    part_request: PartRequestResponse
    purchase_order_id: uuid.UUID
    purchase_order_number: str
    generated_qr_codes: list[str]


class TicketCancelResponse(BaseModel):
    ticket: TicketResponse
    unreserved_part_count: int
    active_dp_ids: list[uuid.UUID]
    active_dp_total: Decimal


class TicketStatusHistoryResponse(BaseModel):
    """Riwayat perubahan status tiket servis (internal)."""

    id: uuid.UUID
    ticket_id: uuid.UUID
    from_status: TicketStatus | None = None
    to_status: TicketStatus
    to_status_label: str
    changed_by_name: str
    notes: str | None = None
    changed_at: datetime


class PublicTrackingHistoryItem(BaseModel):
    """Riwayat perubahan status untuk portal publik — TANPA nama teknisi."""

    status_code: TicketStatus
    status_label: str
    notes: str | None = None
    changed_at: datetime


class ReminderItemResponse(BaseModel):
    ticket_id: uuid.UUID
    ticket_number: str
    device_code: str | None = None
    customer_name: str
    customer_phone: str | None = None
    device_label: str
    status: TicketStatus
    kind: str  # BELUM_DIGARAP | TERLAMBAT | BELUM_DIAMBIL
    kind_label: str
    days_elapsed: int
    estimated_due_at: datetime | None = None
    message: str


class ReminderSummaryResponse(BaseModel):
    total: int
    belum_digarap_count: int
    terlambat_count: int
    belum_diambil_count: int
    items: list[ReminderItemResponse] = Field(default_factory=list)


class PublicTrackingPartItem(BaseModel):
    """Ringkasan sparepart terpasang di portal publik — TANPA HPP."""

    name: str
    quantity: int
    sell_price: Decimal


class PublicTrackingResponse(BaseModel):
    """Response portal publik /track/{token} — TANPA login, TANPA teknisi, TANPA HPP, HP tersamarkan."""

    ticket_number: str
    ticket_type: TicketType
    device_brand: str
    device_model: str
    masked_phone: str
    status_code: TicketStatus
    status_label: str
    initial_complaint: str
    accessories_included: str | None = None
    estimated_duration: str | None = None
    estimated_due_at: datetime | None = None
    estimated_service_fee: Decimal = Decimal("0.00")
    estimated_part_cost: Decimal = Decimal("0.00")
    estimated_total: Decimal | None = None
    dp_paid_total: Decimal = Decimal("0.00")
    approved_parts: list[PublicTrackingPartItem] = Field(default_factory=list)
    status_history: list[PublicTrackingHistoryItem] = Field(default_factory=list)
    is_under_warranty: bool
    created_at: datetime
    updated_at: datetime


class WhatsAppLinkResponse(BaseModel):
    ticket_number: str
    customer_phone: str
    whatsapp_url: str
    message: str
