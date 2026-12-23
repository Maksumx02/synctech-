"""Router Transaksi: PO, Faktur Beli, DP, Checkout Faktur Jual, Void, Stock Opname, & Rutin."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.core.rbac import KASIR_UP, MANAGER_UP, SPV_UP
from app.models import (
    DownPaymentNote,
    PurchaseInvoice,
    PurchaseOrder,
    RecurringExpenseSchedule,
    SalesInvoice,
    StockOpname,
    User,
)
from app.schemas.transactions import (
    DownPaymentCreateRequest,
    DownPaymentResponse,
    DownPaymentSettleCancelRequest,
    PurchaseInvoiceCreateRequest,
    PurchaseInvoiceResponse,
    PurchaseOrderResponse,
    RecurringExpenseCreateRequest,
    RecurringExpenseResponse,
    SalesInvoiceCheckoutRequest,
    SalesInvoiceResponse,
    StockOpnameCreateRequest,
    StockOpnameResponse,
    VoidDocumentRequest,
)
from app.services.inventory_service import InventoryService
from app.services.transaction_service import TransactionService

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


@router.get("/purchase-orders", response_model=list[PurchaseOrderResponse])
def list_purchase_orders(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[PurchaseOrderResponse]:
    rows = db.scalars(select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())).all()
    return [PurchaseOrderResponse.model_validate(po) for po in rows]


@router.get("/purchase-invoices", response_model=list[PurchaseInvoiceResponse])
def list_purchase_invoices(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[PurchaseInvoiceResponse]:
    rows = db.scalars(select(PurchaseInvoice).order_by(PurchaseInvoice.created_at.desc())).all()
    return [PurchaseInvoiceResponse.model_validate(pi) for pi in rows]


@router.post("/purchase-invoices", response_model=PurchaseInvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_purchase_invoice(
    payload: PurchaseInvoiceCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> PurchaseInvoiceResponse:
    inv = TransactionService(db).create_purchase_invoice(payload, actor)
    db.commit()
    db.refresh(inv)
    return PurchaseInvoiceResponse.model_validate(inv)


@router.post("/purchase-invoices/{invoice_id}/void", response_model=PurchaseInvoiceResponse)
def void_purchase_invoice(
    invoice_id: uuid.UUID,
    payload: VoidDocumentRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> PurchaseInvoiceResponse:
    inv = TransactionService(db).void_purchase_invoice(invoice_id, payload.reason, actor)
    db.commit()
    db.refresh(inv)
    return PurchaseInvoiceResponse.model_validate(inv)


@router.get("/down-payments", response_model=list[DownPaymentResponse])
def list_down_payments(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[DownPaymentResponse]:
    rows = db.scalars(select(DownPaymentNote).order_by(DownPaymentNote.created_at.desc())).all()
    return [DownPaymentResponse.model_validate(dp) for dp in rows]


@router.post("/down-payments", response_model=DownPaymentResponse, status_code=status.HTTP_201_CREATED)
def create_down_payment(
    payload: DownPaymentCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> DownPaymentResponse:
    dp = TransactionService(db).create_down_payment(payload, actor)
    db.commit()
    db.refresh(dp)
    return DownPaymentResponse.model_validate(dp)


@router.post("/down-payments/{dp_id}/settle-cancel", response_model=DownPaymentResponse)
def settle_cancelled_dp(
    dp_id: uuid.UUID,
    payload: DownPaymentSettleCancelRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> DownPaymentResponse:
    dp = TransactionService(db).settle_cancelled_dp(dp_id, payload, actor)
    db.commit()
    db.refresh(dp)
    return DownPaymentResponse.model_validate(dp)


@router.get("/sales-invoices", response_model=list[SalesInvoiceResponse])
def list_sales_invoices(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[SalesInvoiceResponse]:
    rows = db.scalars(select(SalesInvoice).order_by(SalesInvoice.created_at.desc())).all()
    return [SalesInvoiceResponse.model_validate(inv) for inv in rows]


@router.post("/sales-invoices/checkout", response_model=SalesInvoiceResponse, status_code=status.HTTP_201_CREATED)
def checkout_sales_invoice(
    payload: SalesInvoiceCheckoutRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> SalesInvoiceResponse:
    inv = TransactionService(db).checkout_sales_invoice(payload, actor)
    db.commit()
    db.refresh(inv)
    return SalesInvoiceResponse.model_validate(inv)


@router.post("/sales-invoices/{invoice_id}/void", response_model=SalesInvoiceResponse)
def void_sales_invoice(
    invoice_id: uuid.UUID,
    payload: VoidDocumentRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> SalesInvoiceResponse:
    inv = TransactionService(db).void_sales_invoice(invoice_id, payload.reason, actor)
    db.commit()
    db.refresh(inv)
    return SalesInvoiceResponse.model_validate(inv)


@router.get("/stock-opnames", response_model=list[StockOpnameResponse])
def list_stock_opnames(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MANAGER_UP)),
) -> list[StockOpnameResponse]:
    rows = db.scalars(select(StockOpname).order_by(StockOpname.created_at.desc())).all()
    return [StockOpnameResponse.model_validate(op) for op in rows]


@router.post("/stock-opnames", response_model=StockOpnameResponse, status_code=status.HTTP_201_CREATED)
def create_stock_opname(
    payload: StockOpnameCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> StockOpnameResponse:
    op = InventoryService(db).create_opname(payload, actor)
    db.commit()
    db.refresh(op)
    return StockOpnameResponse.model_validate(op)


@router.post("/stock-opnames/{opname_id}/approve", response_model=StockOpnameResponse)
def approve_stock_opname(
    opname_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*MANAGER_UP)),
) -> StockOpnameResponse:
    op = InventoryService(db).approve_opname(opname_id, actor)
    db.commit()
    db.refresh(op)
    return StockOpnameResponse.model_validate(op)


@router.get("/recurring-expenses", response_model=list[RecurringExpenseResponse])
def list_recurring_expenses(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[RecurringExpenseResponse]:
    rows = db.scalars(select(RecurringExpenseSchedule).order_by(RecurringExpenseSchedule.due_day_of_month.asc())).all()
    return [RecurringExpenseResponse.model_validate(r) for r in rows]


@router.get("/recurring-expenses/due-reminders", response_model=list[RecurringExpenseResponse])
def list_due_recurring_reminders(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[RecurringExpenseResponse]:
    rows = TransactionService(db).list_due_recurring_reminders()
    return [RecurringExpenseResponse.model_validate(r) for r in rows]


@router.post("/recurring-expenses", response_model=RecurringExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_recurring_expense(
    payload: RecurringExpenseCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*MANAGER_UP)),
) -> RecurringExpenseResponse:
    sched = TransactionService(db).create_recurring_expense(payload, actor)
    db.commit()
    db.refresh(sched)
    return RecurringExpenseResponse.model_validate(sched)
