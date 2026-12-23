"""Router Akuntansi & Audit Log (CoA/Laba-Rugi/Arus Kas/Neraca: Owner; Margin Kotor: Manager+)."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.core.rbac import KASIR_UP, MANAGER_UP, OWNER_ONLY, SPV_UP
from app.models import AuditLog, JournalEntry, User
from app.schemas.accounting import (
    AuditLogResponse,
    BalanceSheetResponse,
    CashBankBalanceRow,
    CashBankTransferRequest,
    CashFlowResponse,
    CoACreateRequest,
    CoAOpeningBalanceRequest,
    CoAResponse,
    GrossMarginReportResponse,
    IncomeStatementResponse,
    JournalEntryResponse,
    PayrollPaymentCreateRequest,
    PayrollPaymentResponse,
)
from app.services.accounting_service import AccountingLedgerService

router = APIRouter(prefix="/api/accounting", tags=["Accounting & Reports"])


@router.get("/coa", response_model=list[CoAResponse])
def list_coa(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[CoAResponse]:
    rows = AccountingLedgerService(db).list_coa()
    return [CoAResponse.model_validate(a) for a in rows]


@router.post("/coa", response_model=CoAResponse, status_code=status.HTTP_201_CREATED)
def create_coa(
    payload: CoACreateRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*OWNER_ONLY)),
) -> CoAResponse:
    acct = AccountingLedgerService(db).create_coa(payload, owner)
    db.commit()
    db.refresh(acct)
    return CoAResponse.model_validate(acct)


@router.patch("/coa/{account_id}/opening-balance", response_model=CoAResponse)
def update_opening_balance(
    account_id: uuid.UUID,
    payload: CoAOpeningBalanceRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*OWNER_ONLY)),
) -> CoAResponse:
    acct = AccountingLedgerService(db).update_opening_balance(
        account_id, payload.opening_balance, payload.reason, owner
    )
    db.commit()
    db.refresh(acct)
    return CoAResponse.model_validate(acct)


@router.get("/cash-bank/accounts", response_model=list[CoAResponse])
def list_cash_bank_accounts(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[CoAResponse]:
    rows = AccountingLedgerService(db).list_cash_bank_accounts()
    return [CoAResponse.model_validate(a) for a in rows]


@router.get("/cash-bank/balances", response_model=list[CashBankBalanceRow])
def get_cash_bank_balances(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MANAGER_UP)),
) -> list[CashBankBalanceRow]:
    return AccountingLedgerService(db).get_cash_bank_balances()


@router.post("/cash-bank/transfer", response_model=JournalEntryResponse, status_code=status.HTTP_201_CREATED)
def transfer_cash_bank(
    payload: CashBankTransferRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*MANAGER_UP)),
) -> JournalEntryResponse:
    entry = AccountingLedgerService(db).transfer_cash_bank(payload, actor)
    db.commit()
    db.refresh(entry)
    return JournalEntryResponse.model_validate(entry)


@router.get("/payroll", response_model=list[PayrollPaymentResponse])
def list_payroll_payments(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> list[PayrollPaymentResponse]:
    return AccountingLedgerService(db).list_payroll_payments(actor, limit=limit)


@router.post("/payroll", response_model=PayrollPaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payroll_payment(
    payload: PayrollPaymentCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> PayrollPaymentResponse:
    res = AccountingLedgerService(db).record_payroll_payment(payload, actor)
    db.commit()
    return res


@router.get("/journals", response_model=list[JournalEntryResponse])
def list_journals(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MANAGER_UP)),
) -> list[JournalEntryResponse]:
    rows = db.scalars(select(JournalEntry).order_by(JournalEntry.created_at.desc()).limit(limit)).all()
    return [JournalEntryResponse.model_validate(j) for j in rows]


@router.get("/reports/gross-margin", response_model=GrossMarginReportResponse)
def report_gross_margin(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MANAGER_UP)),
) -> GrossMarginReportResponse:
    return AccountingLedgerService(db).get_gross_margin_report(start_date=start_date, end_date=end_date)


@router.get("/reports/income-statement", response_model=IncomeStatementResponse)
def report_income_statement(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> IncomeStatementResponse:
    return AccountingLedgerService(db).get_income_statement(start_date=start_date, end_date=end_date)


@router.get("/reports/cash-flow", response_model=CashFlowResponse)
def report_cash_flow(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> CashFlowResponse:
    return AccountingLedgerService(db).get_cash_flow_report(start_date=start_date, end_date=end_date)


@router.get("/reports/balance-sheet", response_model=BalanceSheetResponse)
def report_balance_sheet(
    as_of_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> BalanceSheetResponse:
    return AccountingLedgerService(db).get_balance_sheet(as_of_date=as_of_date)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*SPV_UP)),
) -> list[AuditLogResponse]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [AuditLogResponse.model_validate(a) for a in rows]
