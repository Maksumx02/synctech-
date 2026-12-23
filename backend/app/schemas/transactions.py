"""Pydantic v2 schemas untuk Pembelian, Nota DP, Faktur Jual, Split Payment, Opname, & Beban Rutin."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    DocumentStatus,
    DPStatus,
    PaymentMethod,
    PurchaseInvoiceType,
    PurchaseOrderStatus,
    SalesInvoiceStatus,
    SalesItemType,
    StockOpnameStatus,
)


def _non_blank(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Kolom ini tidak boleh kosong.")
    return cleaned


class VoidDocumentRequest(BaseModel):
    reason: str = Field(min_length=3)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, value: str) -> str:
        return _non_blank(value)


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID | None = None
    description: str
    quantity: int
    estimated_unit_cost: Decimal


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    po_number: str
    supplier_id: uuid.UUID | None = None
    ticket_part_request_id: uuid.UUID | None = None
    approved_by_id: uuid.UUID | None = None
    status: PurchaseOrderStatus
    notes: str | None = None
    items: list[PurchaseOrderItemResponse] = Field(default_factory=list)
    created_at: datetime


class PurchaseInvoiceItemInput(BaseModel):
    item_id: uuid.UUID
    quantity: int = Field(ge=1)
    unit_price: Decimal = Field(ge=0)
    description: str | None = None
    expense_account_id: uuid.UUID | None = None


class PurchaseInvoiceCreateRequest(BaseModel):
    invoice_number: str | None = Field(default=None, max_length=48)
    invoice_type: PurchaseInvoiceType
    supplier_id: uuid.UUID | None = None
    supplier_invoice_ref: str | None = Field(default=None, max_length=64)
    purchase_order_id: uuid.UUID | None = None
    invoice_date: date | None = None
    payment_method: PaymentMethod
    account_id: uuid.UUID | None = None
    shipping_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str | None = None
    items: list[PurchaseInvoiceItemInput] = Field(min_length=1)

    @field_validator("payment_method")
    @classmethod
    def check_purchase_method(cls, value: PaymentMethod) -> PaymentMethod:
        if value not in (
            PaymentMethod.CASH,
            PaymentMethod.BANK_TRANSFER,
            PaymentMethod.QRIS,
            PaymentMethod.CREDIT_AP,
        ):
            raise ValueError("Metode pembayaran Faktur Beli tidak valid.")
        return value


class PurchaseInvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID
    description: str
    quantity: int
    unit_price: Decimal
    allocated_shipping: Decimal
    effective_unit_hpp: Decimal
    line_total: Decimal
    expense_account_id: uuid.UUID | None = None


class PurchaseInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_number: str
    supplier_invoice_ref: str | None = None
    invoice_type: PurchaseInvoiceType
    supplier_id: uuid.UUID | None = None
    purchase_order_id: uuid.UUID | None = None
    invoice_date: date
    payment_method: PaymentMethod
    subtotal: Decimal
    shipping_cost: Decimal
    total_amount: Decimal
    status: DocumentStatus
    void_reason: str | None = None
    journal_entry_id: uuid.UUID | None = None
    void_journal_entry_id: uuid.UUID | None = None
    items: list[PurchaseInvoiceItemResponse] = Field(default_factory=list)
    created_at: datetime


class DownPaymentCreateRequest(BaseModel):
    dp_number: str | None = Field(default=None, max_length=48)
    ticket_id: uuid.UUID
    amount: Decimal = Field(gt=0)
    payment_method: PaymentMethod
    account_id: uuid.UUID | None = None

    @field_validator("payment_method")
    @classmethod
    def check_dp_method(cls, value: PaymentMethod) -> PaymentMethod:
        if value not in (PaymentMethod.CASH, PaymentMethod.BANK_TRANSFER, PaymentMethod.QRIS):
            raise ValueError("Metode pembayaran DP wajib CASH, BANK_TRANSFER, atau QRIS.")
        return value


class DownPaymentSettleCancelRequest(BaseModel):
    refund_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    check_fee_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    refund_method: PaymentMethod = PaymentMethod.CASH
    account_id: uuid.UUID | None = None
    settlement_notes: str | None = None

    @field_validator("refund_method")
    @classmethod
    def check_refund_method(cls, value: PaymentMethod) -> PaymentMethod:
        if value not in (PaymentMethod.CASH, PaymentMethod.BANK_TRANSFER, PaymentMethod.QRIS):
            raise ValueError("Metode refund wajib CASH, BANK_TRANSFER, atau QRIS.")
        return value


class DownPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dp_number: str
    ticket_id: uuid.UUID
    customer_id: uuid.UUID
    amount: Decimal
    payment_method: PaymentMethod
    status: DPStatus
    applied_invoice_id: uuid.UUID | None = None
    refund_amount: Decimal
    check_fee_amount: Decimal
    settlement_notes: str | None = None
    settled_at: datetime | None = None
    journal_entry_id: uuid.UUID | None = None
    settlement_journal_entry_id: uuid.UUID | None = None
    created_at: datetime


class PaymentSplitInput(BaseModel):
    payment_method: PaymentMethod
    account_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=0)
    reference_number: str | None = Field(default=None, max_length=80)

    @field_validator("payment_method")
    @classmethod
    def check_split_method(cls, value: PaymentMethod) -> PaymentMethod:
        if value not in (
            PaymentMethod.CASH,
            PaymentMethod.BANK_TRANSFER,
            PaymentMethod.QRIS,
            PaymentMethod.RECEIVABLE_AR,
        ):
            raise ValueError("Metode pembayaran split tidak valid.")
        return value


class SalesCheckoutItemInput(BaseModel):
    item_type: SalesItemType
    item_id: uuid.UUID | None = None
    description: str = Field(min_length=1, max_length=255)
    quantity: int = Field(default=1, ge=1)
    unit_price: Decimal = Field(ge=0)
    warranty_days: int = 0

    @field_validator("warranty_days")
    @classmethod
    def check_warranty(cls, value: int) -> int:
        if value not in (0, 7, 30, 90):
            raise ValueError("Durasi garansi wajib 0, 7, 30, atau 90 hari.")
        return value


class SalesInvoiceCheckoutRequest(BaseModel):
    """Pelunasan kasir mendukung scan receipt_qr_code, Auto-Potong DP, Split Payment & Piutang."""

    invoice_number: str | None = Field(default=None, max_length=48)
    ticket_id: uuid.UUID | None = None
    receipt_qr_code: str | None = None
    customer_id: uuid.UUID | None = None
    service_fee: Decimal = Field(default=Decimal("0.00"), ge=0)
    service_description: str = Field(default="Jasa Servis Laptop", max_length=255)
    service_warranty_days: int = 30
    extra_items: list[SalesCheckoutItemInput] = Field(default_factory=list)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    payment_splits: list[PaymentSplitInput] = Field(default_factory=list)

    @field_validator("service_warranty_days")
    @classmethod
    def check_warranty(cls, value: int) -> int:
        if value not in (0, 7, 30, 90):
            raise ValueError("Durasi garansi jasa wajib 0, 7, 30, atau 90 hari.")
        return value


class SalesInvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_type: SalesItemType
    item_id: uuid.UUID | None = None
    ticket_part_usage_id: uuid.UUID | None = None
    description: str
    quantity: int
    unit_price: Decimal
    unit_hpp: Decimal
    line_total: Decimal
    warranty_days: int
    warranty_expires_at: date | None = None


class PaymentSplitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payment_method: PaymentMethod
    amount: Decimal
    reference_number: str | None = None
    paid_at: datetime


class SalesInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_number: str
    ticket_id: uuid.UUID | None = None
    customer_id: uuid.UUID
    warranty_qr_code: str
    service_subtotal: Decimal
    parts_subtotal: Decimal
    discount_amount: Decimal
    grand_total: Decimal
    dp_deducted_amount: Decimal
    net_payable_amount: Decimal
    paid_amount: Decimal
    receivable_amount: Decimal
    total_hpp: Decimal
    interruption_reason_snapshot: str | None = None
    status: SalesInvoiceStatus
    void_reason: str | None = None
    journal_entry_id: uuid.UUID | None = None
    void_journal_entry_id: uuid.UUID | None = None
    items: list[SalesInvoiceItemResponse] = Field(default_factory=list)
    payment_splits: list[PaymentSplitResponse] = Field(default_factory=list)
    created_at: datetime


class StockOpnameLineInput(BaseModel):
    item_id: uuid.UUID
    physical_qty: int = Field(ge=0)
    notes: str | None = None


class StockOpnameCreateRequest(BaseModel):
    notes: str | None = None
    lines: list[StockOpnameLineInput] = Field(min_length=1)


class StockOpnameLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID
    system_qty: int
    physical_qty: int
    variance_qty: int
    unit_hpp_snapshot: Decimal
    notes: str | None = None


class StockOpnameResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opname_number: str
    status: StockOpnameStatus
    notes: str | None = None
    created_by_id: uuid.UUID
    approved_by_id: uuid.UUID | None = None
    approved_at: datetime | None = None
    journal_entry_id: uuid.UUID | None = None
    lines: list[StockOpnameLineResponse] = Field(default_factory=list)
    created_at: datetime


class RecurringExpenseCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    due_day_of_month: int = Field(ge=1, le=28)
    reminder_days_before: int = Field(default=3, ge=0, le=14)
    estimated_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    item_id: uuid.UUID
    expense_account_id: uuid.UUID


class RecurringExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    due_day_of_month: int
    reminder_days_before: int
    estimated_amount: Decimal
    item_id: uuid.UUID
    expense_account_id: uuid.UUID
    last_reminded_at: datetime | None = None
    last_paid_period: str | None = None
    is_active: bool
