"""Pydantic v2 schemas untuk Master Data terkunci & pemisahan field HPP untuk Teknisi."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ItemEntityType, OperationalSubType


def _non_blank(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Kolom ini tidak boleh kosong.")
    return cleaned


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return _non_blank(value)


class BrandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_active: bool
    created_at: datetime


class DeviceTypeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return _non_blank(value)


class DeviceTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_active: bool
    created_at: datetime


class CategoryParamDefInput(BaseModel):
    param_order: int = Field(ge=1, le=10)
    param_name: str = Field(min_length=1, max_length=64)
    allowed_values: list[str] = Field(min_length=1)
    is_required: bool = True
    format_template: str = Field(default="{value}", max_length=40)

    @field_validator("param_name")
    @classmethod
    def strip_param_name(cls, value: str) -> str:
        return _non_blank(value)

    @field_validator("allowed_values")
    @classmethod
    def clean_allowed(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values if v and v.strip()]
        if not cleaned:
            raise ValueError("allowed_values wajib memuat minimal 1 pilihan valid.")
        return cleaned


class CategoryParamDefResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    param_order: int
    param_name: str
    allowed_values: list[str]
    is_required: bool
    format_template: str


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    entity_type: ItemEntityType
    operational_subtype: OperationalSubType | None = None
    is_sparepart: bool = False
    parameter_definitions: list[CategoryParamDefInput] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return _non_blank(value)


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    entity_type: ItemEntityType
    operational_subtype: OperationalSubType | None = None
    is_sparepart: bool
    is_active: bool
    parameter_definitions: list[CategoryParamDefResponse] = Field(default_factory=list)


class CustomerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=6, max_length=32)
    address: str | None = None
    is_corporate: bool = False
    credit_limit: Decimal = Field(default=Decimal("0.00"), ge=0)
    qris_payload: str | None = Field(default=None, max_length=512)
    notes: str | None = None

    @field_validator("full_name", "phone")
    @classmethod
    def strip_req(cls, value: str) -> str:
        return _non_blank(value)


class CustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=6, max_length=32)
    address: str | None = None
    is_corporate: bool | None = None
    credit_limit: Decimal | None = Field(default=None, ge=0)
    qris_payload: str | None = Field(default=None, max_length=512)
    notes: str | None = None
    is_active: bool | None = None


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_code: str
    full_name: str
    phone: str
    address: str | None = None
    is_corporate: bool
    credit_limit: Decimal
    qris_payload: str | None = None
    notes: str | None = None
    is_active: bool
    created_at: datetime


class SupplierCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = None
    bank_account: str | None = Field(default=None, max_length=120)
    qris_payload: str | None = Field(default=None, max_length=512)
    notes: str | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return _non_blank(value)


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supplier_code: str
    name: str
    phone: str | None = None
    address: str | None = None
    bank_account: str | None = None
    qris_payload: str | None = None
    notes: str | None = None
    is_active: bool
    created_at: datetime


class ContactCreate(BaseModel):
    """Kontak terpadu: dapat menjadi Pelanggan, Pemasok, atau keduanya sekaligus."""

    customer_code: str | None = Field(default=None, max_length=32)
    supplier_code: str | None = Field(default=None, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=4, max_length=32)
    address: str | None = None
    bank_account: str | None = Field(default=None, max_length=120)
    qris_payload: str | None = Field(default=None, max_length=512)
    is_customer: bool = True
    is_supplier: bool = False
    is_corporate: bool = False
    credit_limit: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str | None = None

    @field_validator("full_name", "phone")
    @classmethod
    def strip_contact_req(cls, value: str) -> str:
        return _non_blank(value)


class ContactUpdate(BaseModel):
    customer_code: str | None = Field(default=None, max_length=32)
    supplier_code: str | None = Field(default=None, max_length=32)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=4, max_length=32)
    address: str | None = None
    bank_account: str | None = Field(default=None, max_length=120)
    qris_payload: str | None = Field(default=None, max_length=512)
    is_customer: bool | None = None
    is_supplier: bool | None = None
    is_corporate: bool | None = None
    credit_limit: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None
    is_active: bool | None = None


class ContactResponse(BaseModel):
    contact_key: str
    customer_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    customer_code: str | None = None
    supplier_code: str | None = None
    full_name: str
    phone: str
    address: str | None = None
    bank_account: str | None = None
    qris_payload: str | None = None
    is_customer: bool
    is_supplier: bool
    is_corporate: bool = False
    credit_limit: Decimal = Decimal("0.00")
    notes: str | None = None
    is_active: bool = True


class ItemCreate(BaseModel):
    sku: str | None = Field(default=None, max_length=48)
    category_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    series_spec: str = Field(min_length=1, max_length=160)
    locked_params: dict[str, str] = Field(default_factory=dict)
    unit: str = Field(default="pcs", min_length=1, max_length=24)
    default_sell_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    default_warranty_days: int = 30
    min_stock_alert: int = Field(default=0, ge=0)
    default_expense_account_id: uuid.UUID | None = None

    @field_validator("sku")
    @classmethod
    def clean_sku(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @field_validator("series_spec", "unit")
    @classmethod
    def strip_req(cls, value: str) -> str:
        return _non_blank(value)

    @field_validator("default_warranty_days")
    @classmethod
    def check_warranty(cls, value: int) -> int:
        if value not in (0, 7, 30, 90):
            raise ValueError("Durasi garansi wajib 0, 7, 30, atau 90 hari.")
        return value


class ItemUpdate(BaseModel):
    series_spec: str | None = Field(default=None, min_length=1, max_length=160)
    default_sell_price: Decimal | None = Field(default=None, ge=0)
    default_warranty_days: int | None = None
    min_stock_alert: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("default_warranty_days")
    @classmethod
    def check_warranty(cls, value: int | None) -> int | None:
        if value is not None and value not in (0, 7, 30, 90):
            raise ValueError("Durasi garansi wajib 0, 7, 30, atau 90 hari.")
        return value


class ItemResponse(BaseModel):
    """Response penuh untuk Admin/Kasir, SPV, Manager, Owner (memuat HPP)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    entity_type: ItemEntityType
    operational_subtype: OperationalSubType | None = None
    category_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    series_spec: str
    locked_params: dict[str, str]
    standardized_name: str
    unit: str
    hpp_average: Decimal
    default_sell_price: Decimal
    default_warranty_days: int
    stock_on_hand: int
    stock_reserved: int
    stock_available: int
    min_stock_alert: int
    default_expense_account_id: uuid.UUID | None = None
    is_active: bool


class ItemTechnicianResponse(BaseModel):
    """Isolasi RBAC: response item untuk Teknisi TANPA hpp_average."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    entity_type: ItemEntityType
    category_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    series_spec: str
    locked_params: dict[str, str]
    standardized_name: str
    unit: str
    default_sell_price: Decimal
    default_warranty_days: int
    stock_on_hand: int
    stock_reserved: int
    stock_available: int
    is_active: bool


class CustomerDeviceCreate(BaseModel):
    device_code: str | None = Field(default=None, max_length=48)
    customer_id: uuid.UUID
    brand_id: uuid.UUID
    device_type_id: uuid.UUID | None = None
    device_model: str = Field(min_length=1, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    asset_label: str | None = Field(default=None, max_length=120)
    notes: str | None = None

    @field_validator("device_model")
    @classmethod
    def strip_model(cls, value: str) -> str:
        return _non_blank(value)


class CustomerDeviceResponse(BaseModel):
    id: uuid.UUID
    device_code: str
    customer_id: uuid.UUID
    customer_name: str
    customer_code: str
    brand_id: uuid.UUID
    brand_name: str
    device_type_id: uuid.UUID | None = None
    device_type_name: str | None = None
    device_model: str
    serial_number: str | None = None
    asset_label: str | None = None
    notes: str | None = None
    is_active: bool
    ticket_count: int = 0
    last_service_at: datetime | None = None
    created_at: datetime


class DeviceHistoryTicketItem(BaseModel):
    """Riwayat servis unit (aman untuk Teknisi & Admin — tanpa HPP/harga sensitif)."""

    id: uuid.UUID
    ticket_number: str
    ticket_type: str
    status: str
    initial_complaint: str
    physical_condition_notes: str | None = None
    diagnosis_damage: str | None = None
    diagnosis_action: str | None = None
    diagnosis_ic_location: str | None = None
    is_under_warranty: bool
    created_at: datetime
    completed_at: datetime | None = None


class CustomerDeviceHistoryResponse(BaseModel):
    device: CustomerDeviceResponse
    tickets: list[DeviceHistoryTicketItem] = Field(default_factory=list)
