"""TransactionService — Pembelian (Ongkir HPP / Beban), Nota DP, Checkout Auto-Potong DP, Split/AR, Void & Rutin."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    ChartOfAccount,
    Customer,
    DocumentStatus,
    DownPaymentNote,
    DPStatus,
    Item,
    ItemEntityType,
    NodeOrigin,
    PartUsageStatus,
    PaymentMethod,
    PaymentSplit,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseInvoiceType,
    PurchaseOrder,
    PurchaseOrderStatus,
    RecurringExpenseSchedule,
    SalesInvoice,
    SalesInvoiceItem,
    SalesInvoiceStatus,
    SalesItemType,
    ServiceTicket,
    SparepartUnitQR,
    SparepartQRStatus,
    StockMovementType,
    SyncStatus,
    TicketPartUsage,
    TicketStatus,
    TicketStatusHistory,
    User,
)
from app.schemas.transactions import (
    DownPaymentCreateRequest,
    DownPaymentSettleCancelRequest,
    PurchaseInvoiceCreateRequest,
    RecurringExpenseCreateRequest,
    SalesInvoiceCheckoutRequest,
)
from app.services.accounting_service import AccountingLedgerService
from app.services.audit_service import AuditService
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import ConflictError, DomainError, NotFoundError
from app.services.inventory_service import InventoryService

ZERO = Decimal("0.00")


class TransactionService:
    """Mengelola dokumen transaksi keuangan beserta integrasi stok & jurnal double-entry."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.ledger = AccountingLedgerService(db)
        self.inventory = InventoryService(db)
        self.audit = AuditService(db)
        self.codes = DocumentCodeGenerator()

    def create_purchase_invoice(
        self,
        payload: PurchaseInvoiceCreateRequest,
        actor: User,
    ) -> PurchaseInvoice:
        node = NodeOrigin(settings.NODE_ORIGIN)
        inv_date = payload.invoice_date or date.today()
        credit_acct = self.ledger.resolve_payment_account(payload.payment_method, payload.account_id)

        resolved_items: list[tuple[Item, int, Decimal, str, uuid.UUID | None]] = []
        line_subtotals: list[Decimal] = []
        quantities: list[int] = []

        for line in payload.items:
            item = self.db.get(Item, line.item_id)
            if item is None:
                raise NotFoundError(f"Item {line.item_id} tidak ditemukan.")
            if payload.invoice_type == PurchaseInvoiceType.SPAREPART_INVENTORY and item.entity_type != ItemEntityType.BARANG_DAGANG:
                raise DomainError(f"Faktur Beli Sparepart hanya boleh memuat BARANG_DAGANG (item '{item.standardized_name}').")
            if payload.invoice_type == PurchaseInvoiceType.OPERATIONAL_EXPENSE and item.entity_type != ItemEntityType.BARANG_OPERASIONAL:
                raise DomainError(f"Faktur Beli Operasional hanya boleh memuat BARANG_OPERASIONAL (item '{item.standardized_name}').")

            sub = (line.unit_price * Decimal(line.quantity)).quantize(Decimal("0.01"))
            resolved_items.append((item, line.quantity, line.unit_price, line.description or item.standardized_name, line.expense_account_id))
            line_subtotals.append(sub)
            quantities.append(line.quantity)

        subtotal = sum(line_subtotals, ZERO)
        shipping = payload.shipping_cost.quantize(Decimal("0.01"))
        allocations = self.inventory.allocate_shipping_proportionally(line_subtotals, quantities, shipping)
        total_amount = subtotal + shipping

        resolved_inv_no = (
            payload.invoice_number.strip()
            if payload.invoice_number and payload.invoice_number.strip()
            else self.codes.purchase_invoice_number()
        )
        if self.db.scalar(select(PurchaseInvoice).where(PurchaseInvoice.invoice_number == resolved_inv_no)) is not None:
            raise ConflictError(f"Nomor Faktur Pembelian '{resolved_inv_no}' sudah digunakan.")

        inv = PurchaseInvoice(
            invoice_number=resolved_inv_no,
            supplier_invoice_ref=payload.supplier_invoice_ref,
            invoice_type=payload.invoice_type,
            supplier_id=payload.supplier_id,
            purchase_order_id=payload.purchase_order_id,
            invoice_date=inv_date,
            payment_method=payload.payment_method,
            credit_account_id=credit_acct.id,
            subtotal=subtotal,
            shipping_cost=shipping,
            total_amount=total_amount,
            status=DocumentStatus.POSTED,
            notes=payload.notes,
            created_by_id=actor.id,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(inv)
        self.db.flush()

        expense_debits: list[tuple[ChartOfAccount, Decimal, str]] = []
        linked_po_qrs: list[SparepartUnitQR] = []
        if payload.purchase_order_id:
            linked_po_qrs = list(
                self.db.scalars(
                    select(SparepartUnitQR).where(
                        SparepartUnitQR.purchase_order_id == payload.purchase_order_id,
                        SparepartUnitQR.status == SparepartQRStatus.ORDERED,
                    )
                ).all()
            )

        for idx, (item, qty, unit_price, desc, exp_acct_id) in enumerate(resolved_items):
            alloc_ship = allocations[idx]
            line_total = line_subtotals[idx] + alloc_ship
            eff_unit_hpp = (line_total / Decimal(qty)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            if payload.invoice_type == PurchaseInvoiceType.OPERATIONAL_EXPENSE:
                target_exp_id = exp_acct_id or item.default_expense_account_id
                if target_exp_id is None:
                    exp_acct = self.ledger.get_account_by_code("6-101")
                else:
                    exp_acct = self.db.get(ChartOfAccount, target_exp_id)
                    if exp_acct is None:
                        raise NotFoundError("Akun beban operasional tidak ditemukan.")
                expense_debits.append((exp_acct, line_total, f"{desc} ({inv.invoice_number})"))
                exp_acct_final: uuid.UUID | None = exp_acct.id
            else:
                exp_acct_final = None

            inv_item = PurchaseInvoiceItem(
                purchase_invoice_id=inv.id,
                item_id=item.id,
                description=desc,
                quantity=qty,
                unit_price=unit_price,
                allocated_shipping=alloc_ship,
                effective_unit_hpp=eff_unit_hpp if payload.invoice_type == PurchaseInvoiceType.SPAREPART_INVENTORY else ZERO,
                line_total=line_total,
                expense_account_id=exp_acct_final,
                node_origin=node,
                sync_status=SyncStatus.PENDING,
            )
            self.db.add(inv_item)
            self.db.flush()

            if payload.invoice_type == PurchaseInvoiceType.SPAREPART_INVENTORY:
                old_qty = item.stock_on_hand
                old_val = Decimal(str(item.hpp_average)) * Decimal(old_qty)
                new_hpp_avg = ((old_val + line_total) / Decimal(old_qty + qty)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                item.hpp_average = new_hpp_avg
                self.inventory.record_stock_movement(
                    item=item,
                    movement_type=StockMovementType.PURCHASE_IN,
                    qty_delta=qty,
                    reserved_delta=0,
                    unit_cost_hpp=eff_unit_hpp,
                    reference_type="PURCHASE_INVOICE",
                    reference_id=inv.id,
                    created_by=actor,
                    notes=f"Penerimaan {inv.invoice_number}",
                )

                # Aktifkan QR dari PO jika ada, atau terbitkan QR baru untuk sisa qty
                assigned = 0
                for qr in list(linked_po_qrs):
                    if assigned >= qty:
                        break
                    if qr.item_id == item.id:
                        qr.purchase_invoice_item_id = inv_item.id
                        qr.unit_hpp = eff_unit_hpp
                        qr.status = SparepartQRStatus.AVAILABLE
                        qr.sync_status = SyncStatus.PENDING
                        linked_po_qrs.remove(qr)
                        assigned += 1
                for _ in range(qty - assigned):
                    self.db.add(
                        SparepartUnitQR(
                            qr_code=self.codes.part_qr_code(),
                            item_id=item.id,
                            purchase_order_id=payload.purchase_order_id,
                            purchase_invoice_item_id=inv_item.id,
                            unit_hpp=eff_unit_hpp,
                            status=SparepartQRStatus.AVAILABLE,
                            node_origin=node,
                            sync_status=SyncStatus.PENDING,
                        )
                    )

        if payload.invoice_type == PurchaseInvoiceType.SPAREPART_INVENTORY:
            journal = self.ledger.post_purchase_sparepart(
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                total_inventory_cost=total_amount,
                credit_account=credit_acct,
                actor=actor,
                entry_date=inv_date,
            )
        else:
            journal = self.ledger.post_purchase_operational(
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                expense_debits=expense_debits,
                credit_account=credit_acct,
                actor=actor,
                entry_date=inv_date,
            )

        inv.journal_entry_id = journal.id
        if payload.purchase_order_id:
            po = self.db.get(PurchaseOrder, payload.purchase_order_id)
            if po is not None:
                po.status = PurchaseOrderStatus.RECEIVED
                po.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.db.refresh(inv)
        return inv

    def void_purchase_invoice(self, invoice_id: uuid.UUID, reason: str, actor: User) -> PurchaseInvoice:
        inv = self.db.get(PurchaseInvoice, invoice_id)
        if inv is None:
            raise NotFoundError("Faktur Beli tidak ditemukan.")
        if inv.status == DocumentStatus.VOIDED:
            raise ConflictError("Faktur Beli sudah di-void.")

        if inv.invoice_type == PurchaseInvoiceType.SPAREPART_INVENTORY:
            for line in inv.items:
                item = self.db.get(Item, line.item_id)
                if item is not None:
                    self.inventory.record_stock_movement(
                        item=item,
                        movement_type=StockMovementType.VOID_RESTORE,
                        qty_delta=-line.quantity,
                        reserved_delta=0,
                        unit_cost_hpp=line.effective_unit_hpp,
                        reference_type="VOID_PURCHASE_INVOICE",
                        reference_id=inv.id,
                        created_by=actor,
                        notes=f"Void Faktur Beli {inv.invoice_number}: {reason}",
                    )

        reversal = None
        if inv.journal_entry_id:
            reversal = self.ledger.post_reversal_entry(
                original_entry_id=inv.journal_entry_id,
                actor=actor,
                reason=reason,
                reference_id=inv.id,
            )
        inv.status = DocumentStatus.VOIDED
        inv.void_reason = reason
        inv.voided_by_id = actor.id
        inv.voided_at = datetime.now(timezone.utc)
        inv.void_journal_entry_id = reversal.id if reversal else None
        inv.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="PURCHASE_INVOICE_VOIDED",
            entity_type="purchase_invoices",
            entity_id=inv.id,
            reason=reason,
            after_data={"invoice_number": inv.invoice_number},
        )
        return inv

    def create_down_payment(self, payload: DownPaymentCreateRequest, actor: User) -> DownPaymentNote:
        ticket = self.db.get(ServiceTicket, payload.ticket_id)
        if ticket is None:
            raise NotFoundError("Tiket servis tidak ditemukan.")
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tidak dapat menerima DP pada tiket yang sudah lunas/batal.")

        cash_acct = self.ledger.resolve_payment_account(payload.payment_method, payload.account_id)
        resolved_dp_no = (
            payload.dp_number.strip()
            if payload.dp_number and payload.dp_number.strip()
            else self.codes.dp_number()
        )
        if self.db.scalar(select(DownPaymentNote).where(DownPaymentNote.dp_number == resolved_dp_no)) is not None:
            raise ConflictError(f"Nomor Nota DP '{resolved_dp_no}' sudah digunakan.")

        dp = DownPaymentNote(
            dp_number=resolved_dp_no,
            ticket_id=ticket.id,
            customer_id=ticket.customer_id,
            amount=payload.amount.quantize(Decimal("0.01")),
            payment_method=payload.payment_method,
            cash_account_id=cash_acct.id,
            status=DPStatus.ACTIVE,
            created_by_id=actor.id,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(dp)
        self.db.flush()

        journal = self.ledger.post_nota_dp(
            dp_id=dp.id,
            dp_number=dp.dp_number,
            amount=dp.amount,
            cash_account=cash_acct,
            actor=actor,
        )
        dp.journal_entry_id = journal.id
        self.db.flush()
        return dp

    def settle_cancelled_dp(
        self,
        dp_id: uuid.UUID,
        payload: DownPaymentSettleCancelRequest,
        actor: User,
    ) -> DownPaymentNote:
        """Penyelesaian Nota DP saat tiket BATAL: Refund Penuh atau Potong Biaya Cek."""
        dp = self.db.get(DownPaymentNote, dp_id)
        if dp is None:
            raise NotFoundError("Nota DP tidak ditemukan.")
        if dp.status != DPStatus.ACTIVE:
            raise ConflictError(f"Nota DP berstatus '{dp.status.value}' dan tidak dapat diselesaikan lagi.")

        ticket = self.db.get(ServiceTicket, dp.ticket_id)
        if ticket is None or ticket.status != TicketStatus.BATAL:
            raise DomainError("Penyelesaian Refund/Potong Biaya Cek hanya berlaku untuk tiket berstatus BATAL.")

        refund = payload.refund_amount.quantize(Decimal("0.01"))
        check_fee = payload.check_fee_amount.quantize(Decimal("0.01"))
        if (refund + check_fee) != dp.amount:
            raise DomainError(
                f"Total refund ({refund}) + biaya cek ({check_fee}) wajib tepat sama dengan nilai DP ({dp.amount})."
            )

        refund_acct = self.ledger.resolve_payment_account(payload.refund_method, payload.account_id)
        journal = self.ledger.post_cancel_dp_settlement(
            dp_id=dp.id,
            dp_number=dp.dp_number,
            dp_amount=dp.amount,
            refund_amount=refund,
            check_fee_amount=check_fee,
            refund_account=refund_acct,
            actor=actor,
        )

        if check_fee == ZERO:
            dp.status = DPStatus.REFUNDED_FULL
        elif refund == ZERO:
            dp.status = DPStatus.FORFEITED_CHECK_FEE
        else:
            dp.status = DPStatus.PARTIAL_CHECK_FEE

        dp.refund_amount = refund
        dp.check_fee_amount = check_fee
        dp.settlement_notes = payload.settlement_notes
        dp.settled_at = datetime.now(timezone.utc)
        dp.settlement_journal_entry_id = journal.id
        dp.sync_status = SyncStatus.PENDING
        self.db.flush()

        self.audit.log(
            actor=actor,
            action="DP_SETTLED_ON_CANCEL",
            entity_type="down_payment_notes",
            entity_id=dp.id,
            reason=payload.settlement_notes,
            after_data={
                "status": dp.status.value,
                "refund_amount": str(refund),
                "check_fee_amount": str(check_fee),
            },
        )
        return dp

    def checkout_sales_invoice(
        self,
        payload: SalesInvoiceCheckoutRequest,
        actor: User,
    ) -> SalesInvoice:
        """Pelunasan kasir: Auto-Potong DP, Split Payment, Piutang Korporat, HPP & QR Garansi."""
        node = NodeOrigin(settings.NODE_ORIGIN)
        ticket: ServiceTicket | None = None
        if payload.ticket_id:
            ticket = self.db.get(ServiceTicket, payload.ticket_id)
        elif payload.receipt_qr_code:
            ticket = self.db.scalar(
                select(ServiceTicket).where(ServiceTicket.receipt_qr_code == payload.receipt_qr_code)
            )
            if ticket is None:
                raise NotFoundError(f"QR Tanda Terima '{payload.receipt_qr_code}' tidak ditemukan.")

        if ticket is not None:
            if ticket.status == TicketStatus.LUNAS:
                raise ConflictError("Tiket sudah dilunasi sebelumnya.")
            if ticket.status == TicketStatus.BATAL:
                raise DomainError("Tiket berstatus BATAL tidak dapat diterbitkan Faktur Jual.")
            customer = self.db.get(Customer, ticket.customer_id)
        else:
            if payload.customer_id is None:
                raise DomainError("Wajib menyertakan ticket_id/receipt_qr_code atau customer_id.")
            customer = self.db.get(Customer, payload.customer_id)

        if customer is None:
            raise NotFoundError("Pelanggan tidak ditemukan.")

        # Susun baris Faktur Jual
        invoice_lines_data: list[dict] = []
        service_subtotal = ZERO
        parts_subtotal = ZERO
        check_fee_subtotal = ZERO
        total_hpp = ZERO
        today = date.today()

        # Biaya jasa servis (RMA masih dalam masa garansi -> otomatis Rp 0)
        eff_service_fee = payload.service_fee.quantize(Decimal("0.01"))
        if ticket is not None and ticket.is_under_warranty and ticket.ticket_type.value == "GARANSI_RMA":
            eff_service_fee = ZERO
        if eff_service_fee > ZERO:
            service_subtotal += eff_service_fee
            invoice_lines_data.append(
                {
                    "item_type": SalesItemType.SERVICE_FEE,
                    "item_id": None,
                    "ticket_part_usage_id": None,
                    "description": payload.service_description,
                    "quantity": 1,
                    "unit_price": eff_service_fee,
                    "unit_hpp": ZERO,
                    "line_total": eff_service_fee,
                    "warranty_days": payload.service_warranty_days,
                }
            )

        # Sparepart reserved/installed pada tiket
        active_usages: list[TicketPartUsage] = []
        if ticket is not None:
            active_usages = list(
                self.db.scalars(
                    select(TicketPartUsage).where(
                        TicketPartUsage.ticket_id == ticket.id,
                        TicketPartUsage.usage_status.in_([PartUsageStatus.RESERVED, PartUsageStatus.INSTALLED]),
                    )
                ).all()
            )
            for usage in active_usages:
                item = self.db.get(Item, usage.item_id)
                assert item is not None
                lt = (Decimal(str(usage.unit_sell_price)) * Decimal(usage.quantity)).quantize(Decimal("0.01"))
                hpp_line = (Decimal(str(usage.unit_hpp_snapshot)) * Decimal(usage.quantity)).quantize(Decimal("0.01"))
                parts_subtotal += lt
                total_hpp += hpp_line
                invoice_lines_data.append(
                    {
                        "item_type": SalesItemType.SPAREPART,
                        "item_id": item.id,
                        "ticket_part_usage_id": usage.id,
                        "description": item.standardized_name,
                        "quantity": usage.quantity,
                        "unit_price": usage.unit_sell_price,
                        "unit_hpp": usage.unit_hpp_snapshot,
                        "line_total": lt,
                        "warranty_days": usage.warranty_days,
                        "_usage_obj": usage,
                        "_item_obj": item,
                    }
                )

        # Extra items (mis. penjualan sparepart langsung / jasa cek tambahan)
        for extra in payload.extra_items:
            lt = (extra.unit_price * Decimal(extra.quantity)).quantize(Decimal("0.01"))
            u_hpp = ZERO
            item_obj: Item | None = None
            if extra.item_type == SalesItemType.SPAREPART:
                if extra.item_id is None:
                    raise DomainError("Item sparepart ekstra wajib menyertakan item_id.")
                item_obj = self.db.get(Item, extra.item_id)
                if item_obj is None:
                    raise NotFoundError(f"Item {extra.item_id} tidak ditemukan.")
                u_hpp = Decimal(str(item_obj.hpp_average))
                total_hpp += (u_hpp * Decimal(extra.quantity)).quantize(Decimal("0.01"))
                parts_subtotal += lt
            elif extra.item_type == SalesItemType.CHECK_FEE:
                check_fee_subtotal += lt
            else:
                service_subtotal += lt

            invoice_lines_data.append(
                {
                    "item_type": extra.item_type,
                    "item_id": extra.item_id,
                    "ticket_part_usage_id": None,
                    "description": extra.description,
                    "quantity": extra.quantity,
                    "unit_price": extra.unit_price,
                    "unit_hpp": u_hpp,
                    "line_total": lt,
                    "warranty_days": extra.warranty_days,
                    "_item_obj": item_obj,
                }
            )

        gross_total = service_subtotal + parts_subtotal + check_fee_subtotal
        discount = payload.discount_amount.quantize(Decimal("0.01"))
        if discount > gross_total:
            raise DomainError("Diskon tidak boleh melebihi total tagihan.")
        grand_total = gross_total - discount

        # Alokasi diskon ke pendapatan (jasa -> sparepart -> jasa cek) agar jurnal presisi seimbang
        rem_disc = discount
        svc_disc = min(service_subtotal, rem_disc)
        service_net = service_subtotal - svc_disc
        rem_disc -= svc_disc
        part_disc = min(parts_subtotal, rem_disc)
        parts_net = parts_subtotal - part_disc
        rem_disc -= part_disc
        check_net = check_fee_subtotal - rem_disc

        # Auto-Potong DP aktif pada tiket
        active_dps: list[DownPaymentNote] = []
        dp_available = ZERO
        if ticket is not None:
            active_dps = list(
                self.db.scalars(
                    select(DownPaymentNote).where(
                        DownPaymentNote.ticket_id == ticket.id,
                        DownPaymentNote.status == DPStatus.ACTIVE,
                    )
                ).all()
            )
            dp_available = sum((Decimal(str(dp.amount)) for dp in active_dps), ZERO)

        if dp_available > grand_total:
            raise DomainError(
                f"Saldo DP aktif ({dp_available}) melebihi total tagihan ({grand_total}); "
                "selesaikan kelebihan refund DP terlebih dahulu."
            )
        dp_deducted = dp_available
        net_payable = grand_total - dp_deducted

        # Validasi split payment & Piutang Usaha korporat
        splits_total = sum((s.amount.quantize(Decimal("0.01")) for s in payload.payment_splits), ZERO)
        if splits_total != net_payable:
            raise DomainError(
                f"Total pembayaran split ({splits_total}) wajib tepat sama dengan sisa tagihan ({net_payable})."
            )

        paid_amount = ZERO
        receivable_amount = ZERO
        for split in payload.payment_splits:
            amt = split.amount.quantize(Decimal("0.01"))
            if split.payment_method == PaymentMethod.RECEIVABLE_AR:
                if not customer.is_corporate:
                    raise DomainError(
                        "Pembayaran tempo / Piutang Usaha hanya diperbolehkan untuk pelanggan korporat terdaftar."
                    )
                receivable_amount += amt
            else:
                paid_amount += amt

        if receivable_amount > ZERO and Decimal(str(customer.credit_limit)) > ZERO:
            existing_ar = self.db.scalar(
                select(func.coalesce(func.sum(SalesInvoice.receivable_amount), 0)).where(
                    SalesInvoice.customer_id == customer.id,
                    SalesInvoice.status.in_([SalesInvoiceStatus.UNPAID, SalesInvoiceStatus.PARTIAL]),
                )
            )
            if Decimal(str(existing_ar)) + receivable_amount > Decimal(str(customer.credit_limit)):
                raise DomainError("Total piutang melampaui limit kredit pelanggan korporat.")

        if net_payable == ZERO or receivable_amount == ZERO:
            inv_status = SalesInvoiceStatus.PAID
        elif paid_amount > ZERO:
            inv_status = SalesInvoiceStatus.PARTIAL
        else:
            inv_status = SalesInvoiceStatus.UNPAID

        resolved_sales_no = (
            payload.invoice_number.strip()
            if payload.invoice_number and payload.invoice_number.strip()
            else self.codes.sales_invoice_number()
        )
        if self.db.scalar(select(SalesInvoice).where(SalesInvoice.invoice_number == resolved_sales_no)) is not None:
            raise ConflictError(f"Nomor Faktur Penjualan '{resolved_sales_no}' sudah digunakan.")

        sales_inv = SalesInvoice(
            invoice_number=resolved_sales_no,
            ticket_id=ticket.id if ticket else None,
            customer_id=customer.id,
            warranty_qr_code=self.codes.warranty_qr_code(),
            service_subtotal=service_subtotal,
            parts_subtotal=parts_subtotal,
            discount_amount=discount,
            grand_total=grand_total,
            dp_deducted_amount=dp_deducted,
            net_payable_amount=net_payable,
            paid_amount=paid_amount,
            receivable_amount=receivable_amount,
            total_hpp=total_hpp,
            interruption_reason_snapshot=ticket.interruption_reason if ticket and ticket.is_interrupted_finish else None,
            status=inv_status,
            created_by_id=actor.id,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(sales_inv)
        self.db.flush()

        # Simpan item faktur & keluarkan stok fisik
        for line in invoice_lines_data:
            w_days = line["warranty_days"]
            expires_at = today + timedelta(days=w_days) if w_days > 0 else None
            self.db.add(
                SalesInvoiceItem(
                    sales_invoice_id=sales_inv.id,
                    item_type=line["item_type"],
                    item_id=line["item_id"],
                    ticket_part_usage_id=line["ticket_part_usage_id"],
                    description=line["description"],
                    quantity=line["quantity"],
                    unit_price=line["unit_price"],
                    unit_hpp=line["unit_hpp"],
                    line_total=line["line_total"],
                    warranty_days=w_days,
                    warranty_expires_at=expires_at,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )

            usage_obj: TicketPartUsage | None = line.get("_usage_obj")
            item_obj: Item | None = line.get("_item_obj")
            if usage_obj is not None and item_obj is not None:
                self.inventory.record_stock_movement(
                    item=item_obj,
                    movement_type=StockMovementType.SALE_OUT,
                    qty_delta=-usage_obj.quantity,
                    reserved_delta=-usage_obj.quantity,
                    unit_cost_hpp=usage_obj.unit_hpp_snapshot,
                    reference_type="SALES_INVOICE",
                    reference_id=sales_inv.id,
                    created_by=actor,
                    notes=f"Terjual pada {sales_inv.invoice_number}",
                )
                usage_obj.usage_status = PartUsageStatus.INVOICED
                usage_obj.sync_status = SyncStatus.PENDING
                if usage_obj.sparepart_unit_qr_id:
                    qr = self.db.get(SparepartUnitQR, usage_obj.sparepart_unit_qr_id)
                    if qr is not None:
                        qr.status = SparepartQRStatus.INSTALLED
                        qr.sync_status = SyncStatus.PENDING
            elif item_obj is not None:
                self.inventory.record_stock_movement(
                    item=item_obj,
                    movement_type=StockMovementType.SALE_OUT,
                    qty_delta=-line["quantity"],
                    reserved_delta=0,
                    unit_cost_hpp=line["unit_hpp"],
                    reference_type="SALES_INVOICE",
                    reference_id=sales_inv.id,
                    created_by=actor,
                    notes=f"Penjualan langsung {sales_inv.invoice_number}",
                )

        # Simpan PaymentSplit & siapkan debit jurnal
        now = datetime.now(timezone.utc)
        payment_debits: list[tuple[ChartOfAccount, Decimal, str]] = []
        for split in payload.payment_splits:
            acct = self.ledger.resolve_payment_account(split.payment_method, split.account_id)
            amt = split.amount.quantize(Decimal("0.01"))
            self.db.add(
                PaymentSplit(
                    sales_invoice_id=sales_inv.id,
                    payment_method=split.payment_method,
                    account_id=acct.id,
                    amount=amt,
                    reference_number=split.reference_number,
                    paid_at=now,
                    received_by_id=actor.id,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )
            payment_debits.append((acct, amt, f"{split.payment_method.value} {sales_inv.invoice_number}"))

        # Tandai Nota DP sudah terpotong
        for dp in active_dps:
            dp.status = DPStatus.APPLIED
            dp.applied_invoice_id = sales_inv.id
            dp.settled_at = now
            dp.sync_status = SyncStatus.PENDING

        # Bentuk jurnal seimbang jika ada nilai transaksi
        if grand_total > ZERO or total_hpp > ZERO:
            journal = self.ledger.post_sales_invoice(
                invoice_id=sales_inv.id,
                invoice_number=sales_inv.invoice_number,
                payment_debits=payment_debits,
                dp_deducted=dp_deducted,
                service_revenue=service_net,
                parts_revenue=parts_net,
                check_fee_revenue=check_net,
                total_hpp=total_hpp,
                actor=actor,
            )
            sales_inv.journal_entry_id = journal.id

        if ticket is not None:
            old_status = ticket.status
            ticket.status = TicketStatus.LUNAS
            ticket.sync_status = SyncStatus.PENDING
            self.db.add(
                TicketStatusHistory(
                    ticket_id=ticket.id,
                    from_status=old_status,
                    to_status=TicketStatus.LUNAS,
                    changed_by_id=actor.id,
                    notes=f"Lunas via Faktur {sales_inv.invoice_number}",
                    changed_at=now,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )

        self.db.flush()
        self.db.refresh(sales_inv)
        return sales_inv

    def void_sales_invoice(self, invoice_id: uuid.UUID, reason: str, actor: User) -> SalesInvoice:
        """Void Faktur Jual oleh SPV+: jurnal pembalik penuh + pengembalian stok."""
        sales_inv = self.db.get(SalesInvoice, invoice_id)
        if sales_inv is None:
            raise NotFoundError("Faktur Jual tidak ditemukan.")
        if sales_inv.status == SalesInvoiceStatus.VOIDED:
            raise ConflictError("Faktur Jual sudah di-void.")

        for line in sales_inv.items:
            if line.item_type == SalesItemType.SPAREPART and line.item_id is not None:
                item = self.db.get(Item, line.item_id)
                if item is not None:
                    self.inventory.record_stock_movement(
                        item=item,
                        movement_type=StockMovementType.VOID_RESTORE,
                        qty_delta=line.quantity,
                        reserved_delta=0,
                        unit_cost_hpp=line.unit_hpp,
                        reference_type="VOID_SALES_INVOICE",
                        reference_id=sales_inv.id,
                        created_by=actor,
                        notes=f"Void Faktur Jual {sales_inv.invoice_number}: {reason}",
                    )

        reversal = None
        if sales_inv.journal_entry_id:
            reversal = self.ledger.post_reversal_entry(
                original_entry_id=sales_inv.journal_entry_id,
                actor=actor,
                reason=reason,
                reference_id=sales_inv.id,
            )
        sales_inv.status = SalesInvoiceStatus.VOIDED
        sales_inv.void_reason = reason
        sales_inv.voided_by_id = actor.id
        sales_inv.voided_at = datetime.now(timezone.utc)
        sales_inv.void_journal_entry_id = reversal.id if reversal else None
        sales_inv.sync_status = SyncStatus.PENDING
        self.db.flush()

        self.audit.log(
            actor=actor,
            action="SALES_INVOICE_VOIDED",
            entity_type="sales_invoices",
            entity_id=sales_inv.id,
            reason=reason,
            after_data={"invoice_number": sales_inv.invoice_number},
        )
        return sales_inv

    def create_recurring_expense(
        self,
        payload: RecurringExpenseCreateRequest,
        actor: User,
    ) -> RecurringExpenseSchedule:
        if self.db.scalar(select(RecurringExpenseSchedule).where(RecurringExpenseSchedule.name == payload.name)):
            raise ConflictError(f"Jadwal beban rutin '{payload.name}' sudah ada.")
        sched = RecurringExpenseSchedule(
            name=payload.name,
            due_day_of_month=payload.due_day_of_month,
            reminder_days_before=payload.reminder_days_before,
            estimated_amount=payload.estimated_amount,
            item_id=payload.item_id,
            expense_account_id=payload.expense_account_id,
            is_active=True,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(sched)
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="RECURRING_EXPENSE_CREATED",
            entity_type="recurring_expense_schedules",
            entity_id=sched.id,
            after_data={"name": sched.name, "due_day": sched.due_day_of_month},
        )
        return sched

    def list_due_recurring_reminders(self, today: date | None = None) -> list[RecurringExpenseSchedule]:
        """Kembalikan jadwal beban rutin yang masuk jendela pengingat H-3 & belum dibayar bulan ini."""
        ref = today or date.today()
        period = ref.strftime("%Y-%m")
        schedules = list(
            self.db.scalars(
                select(RecurringExpenseSchedule).where(RecurringExpenseSchedule.is_active.is_(True))
            ).all()
        )
        due: list[RecurringExpenseSchedule] = []
        for s in schedules:
            if s.last_paid_period == period:
                continue
            due_date = date(ref.year, ref.month, s.due_day_of_month)
            days_until = (due_date - ref).days
            if days_until <= s.reminder_days_before:
                due.append(s)
        return due
