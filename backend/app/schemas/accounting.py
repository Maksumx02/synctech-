"""Pydantic v2 schemas untuk CoA, Jurnal Double-Entry, Laporan Keuangan, & Audit Log."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountType, JournalReferenceType, NormalBalance


class CoACreateRequest(BaseModel):
    code: str = Field(min_length=3, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    account_type: AccountType
    normal_balance: NormalBalance
    parent_id: uuid.UUID | None = None
    is_cash_or_bank: bool = False
    opening_balance: Decimal = Field(default=Decimal("0.00"))


class CoAOpeningBalanceRequest(BaseModel):
    opening_balance: Decimal
    reason: str = Field(min_length=3)


class CashBankBalanceRow(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    opening_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    current_balance: Decimal
    is_active: bool


class CashBankTransferRequest(BaseModel):
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal = Field(gt=0)
    notes: str | None = Field(default=None, max_length=255)


PayrollCategory = Literal["GAJI", "HONOR", "UANG_MAKAN"]


class PayrollPaymentCreateRequest(BaseModel):
    category: PayrollCategory
    recipient_name: str = Field(min_length=2, max_length=120)
    amount: Decimal = Field(gt=0)
    account_id: uuid.UUID | None = None
    period_label: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=255)


class PayrollPaymentResponse(BaseModel):
    id: uuid.UUID
    journal_number: str
    entry_date: date
    category: PayrollCategory
    recipient_name: str
    amount: Decimal
    account_code: str
    account_name: str
    description: str
    created_at: datetime


class CoAResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    account_type: AccountType
    normal_balance: NormalBalance
    parent_id: uuid.UUID | None = None
    is_system_account: bool
    is_cash_or_bank: bool
    opening_balance: Decimal
    is_active: bool


class JournalLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    debit: Decimal
    credit: Decimal
    memo: str | None = None


class JournalEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    journal_number: str
    entry_date: date
    description: str
    reference_type: JournalReferenceType
    reference_id: uuid.UUID | None = None
    is_reversal: bool
    reversed_entry_id: uuid.UUID | None = None
    is_posted: bool
    created_by_id: uuid.UUID
    lines: list[JournalLineResponse] = Field(default_factory=list)
    created_at: datetime


class TrialBalanceRow(BaseModel):
    account_code: str
    account_name: str
    account_type: AccountType
    normal_balance: NormalBalance
    total_debit: Decimal
    total_credit: Decimal
    balance: Decimal


class GrossMarginReportResponse(BaseModel):
    """Laporan margin kotor (Manager/Owner — tanpa ekspos laba bersih jika tidak perlu)."""

    start_date: date | None = None
    end_date: date | None = None
    service_revenue: Decimal
    sparepart_revenue: Decimal
    check_fee_revenue: Decimal
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal


class IncomeStatementResponse(BaseModel):
    """Laporan Laba-Rugi bersih (eksklusif Owner)."""

    start_date: date | None = None
    end_date: date | None = None
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    total_operating_expense: Decimal
    net_profit: Decimal
    breakdown: list[TrialBalanceRow]


class CashFlowResponse(BaseModel):
    """Ringkasan Arus Kas akun kas/bank/QRIS (eksklusif Owner)."""

    start_date: date | None = None
    end_date: date | None = None
    cash_in: Decimal
    cash_out: Decimal
    net_cash_flow: Decimal
    accounts: list[TrialBalanceRow]


class BalanceSheetResponse(BaseModel):
    """Neraca saldo akhir Aset vs Kewajiban + Ekuitas (eksklusif Owner)."""

    as_of_date: date
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    current_period_net_profit: Decimal
    is_balanced: bool
    rows: list[TrialBalanceRow]


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_role: str
    action: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    reason: str | None = None
    before_data: dict[str, Any] | None = None
    after_data: dict[str, Any] | None = None
    ip_address: str | None = None
    node_origin: str
    created_at: datetime
