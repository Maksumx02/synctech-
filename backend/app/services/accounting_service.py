"""AccountingLedgerService — Double-Entry Ledger otomatis & laporan keuangan."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    AccountType,
    ChartOfAccount,
    JournalEntry,
    JournalLine,
    JournalReferenceType,
    NodeOrigin,
    NormalBalance,
    PaymentMethod,
    SyncStatus,
    User,
    UserRole,
)
from app.schemas.accounting import (
    BalanceSheetResponse,
    CashBankBalanceRow,
    CashBankTransferRequest,
    CashFlowResponse,
    CoACreateRequest,
    GrossMarginReportResponse,
    IncomeStatementResponse,
    PayrollPaymentCreateRequest,
    PayrollPaymentResponse,
    TrialBalanceRow,
)
from app.services.audit_service import AuditService
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

ZERO = Decimal("0.00")

# Pemetaan metode pembayaran ke kode akun baku CoA (Blueprint Sec 5)
PAYMENT_METHOD_ACCOUNT_CODE: dict[PaymentMethod, str] = {
    PaymentMethod.CASH: "1-101",
    PaymentMethod.BANK_TRANSFER: "1-102",
    PaymentMethod.QRIS: "1-103",
    PaymentMethod.RECEIVABLE_AR: "1-201",
    PaymentMethod.CREDIT_AP: "2-101",
}

PAYROLL_CATEGORY_ACCOUNT_CODE: dict[str, str] = {
    "GAJI": "6-201",
    "HONOR": "6-202",
    "UANG_MAKAN": "6-203",
}
PAYROLL_CODE_TO_CATEGORY: dict[str, str] = {v: k for k, v in PAYROLL_CATEGORY_ACCOUNT_CODE.items()}
PAYROLL_CATEGORY_LABELS: dict[str, str] = {
    "GAJI": "Gaji Karyawan",
    "HONOR": "Honor Magang/Junior",
    "UANG_MAKAN": "Uang Makan",
}


class AccountingLedgerService:
    """Mengelola jurnal double-entry seimbang (SUM Debit = SUM Kredit) & laporan keuangan."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.codes = DocumentCodeGenerator()
        self.audit = AuditService(db)

    def get_account_by_code(self, code: str) -> ChartOfAccount:
        acct = self.db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == code))
        if acct is None:
            raise NotFoundError(f"Akun CoA '{code}' tidak ditemukan. Pastikan seed.py sudah dijalankan.")
        return acct

    def get_account_for_payment_method(self, method: PaymentMethod) -> ChartOfAccount:
        code = PAYMENT_METHOD_ACCOUNT_CODE.get(method)
        if not code:
            raise DomainError(f"Metode pembayaran {method.value} tidak memiliki pemetaan akun CoA.")
        return self.get_account_by_code(code)

    def resolve_payment_account(
        self,
        method: PaymentMethod,
        account_id: uuid.UUID | None = None,
    ) -> ChartOfAccount:
        """Izinkan pemilihan akun spesifik (mis. QRIS Bank, QRIS DANA, E-Wallet, Bank lain)."""
        if account_id is not None and method in (
            PaymentMethod.CASH,
            PaymentMethod.BANK_TRANSFER,
            PaymentMethod.QRIS,
        ):
            acct = self.db.get(ChartOfAccount, account_id)
            if acct is None or not acct.is_active:
                raise NotFoundError("Akun kas/bank yang dipilih tidak ditemukan atau nonaktif.")
            if not acct.is_cash_or_bank:
                raise DomainError(f"Akun '{acct.code} {acct.name}' bukan akun kas/bank/QRIS.")
            return acct
        return self.get_account_for_payment_method(method)

    def list_cash_bank_accounts(self) -> list[ChartOfAccount]:
        return list(
            self.db.scalars(
                select(ChartOfAccount)
                .where(ChartOfAccount.is_cash_or_bank.is_(True), ChartOfAccount.is_active.is_(True))
                .order_by(ChartOfAccount.code.asc())
            ).all()
        )

    def get_cash_bank_balances(self) -> list[CashBankBalanceRow]:
        accounts = self.list_cash_bank_accounts()
        acct_ids = [a.id for a in accounts]
        totals: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
        if acct_ids:
            rows = self.db.execute(
                select(
                    JournalLine.account_id,
                    func.coalesce(func.sum(JournalLine.debit), 0).label("sum_d"),
                    func.coalesce(func.sum(JournalLine.credit), 0).label("sum_c"),
                )
                .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
                .where(JournalEntry.is_posted.is_(True), JournalLine.account_id.in_(acct_ids))
                .group_by(JournalLine.account_id)
            ).all()
            totals = {r.account_id: (Decimal(str(r.sum_d)), Decimal(str(r.sum_c))) for r in rows}

        result: list[CashBankBalanceRow] = []
        for a in accounts:
            d, c = totals.get(a.id, (ZERO, ZERO))
            opening = Decimal(str(a.opening_balance))
            bal = (opening + d - c).quantize(Decimal("0.01"))
            result.append(
                CashBankBalanceRow(
                    id=a.id,
                    code=a.code,
                    name=a.name,
                    opening_balance=opening.quantize(Decimal("0.01")),
                    total_debit=d.quantize(Decimal("0.01")),
                    total_credit=c.quantize(Decimal("0.01")),
                    current_balance=bal,
                    is_active=a.is_active,
                )
            )
        return result

    def transfer_cash_bank(self, payload: CashBankTransferRequest, actor: User) -> JournalEntry:
        """Transfer antar akun Kas / Bank / QRIS (Debit Tujuan, Kredit Sumber)."""
        if payload.from_account_id == payload.to_account_id:
            raise DomainError("Akun asal dan akun tujuan transfer tidak boleh sama.")
        src = self.db.get(ChartOfAccount, payload.from_account_id)
        dst = self.db.get(ChartOfAccount, payload.to_account_id)
        if src is None or dst is None:
            raise NotFoundError("Akun kas/bank asal atau tujuan tidak ditemukan.")
        if not src.is_cash_or_bank or not dst.is_cash_or_bank:
            raise DomainError("Transfer hanya diperbolehkan antar akun kas/bank/QRIS.")

        amt = payload.amount.quantize(Decimal("0.01"))
        note = (payload.notes or "").strip() or f"Transfer {src.name} -> {dst.name}"
        entry = self.create_balanced_journal(
            entry_date=date.today(),
            description=note,
            reference_type=JournalReferenceType.CASH_TRANSFER,
            reference_id=None,
            lines=[
                (dst, amt, ZERO, f"Masuk dari {src.code} {src.name}"),
                (src, ZERO, amt, f"Keluar ke {dst.code} {dst.name}"),
            ],
            created_by=actor,
        )
        self.audit.log(
            actor=actor,
            action="CASH_BANK_TRANSFER",
            entity_type="journal_entries",
            entity_id=entry.id,
            reason=note,
            after_data={"from": src.code, "to": dst.code, "amount": str(amt)},
        )
        return entry

    def record_payroll_payment(
        self,
        payload: PayrollPaymentCreateRequest,
        actor: User,
    ) -> PayrollPaymentResponse:
        """Catat pembayaran Gaji (6-201), Honor (6-202), atau Uang Makan (6-203)."""
        if payload.category in ("GAJI", "HONOR") and actor.role not in (UserRole.MANAGER, UserRole.OWNER):
            raise ForbiddenError("Hanya Manager atau Owner yang berhak mencatat pembayaran Gaji dan Honor.")

        expense_code = PAYROLL_CATEGORY_ACCOUNT_CODE[payload.category]
        expense_acct = self.get_account_by_code(expense_code)
        funding_acct = self.resolve_payment_account(PaymentMethod.CASH, payload.account_id)

        recipient = payload.recipient_name.strip()
        amt = payload.amount.quantize(Decimal("0.01"))
        label = PAYROLL_CATEGORY_LABELS[payload.category]
        parts = [f"{label} - {recipient}"]
        if payload.period_label and payload.period_label.strip():
            parts.append(f"Periode: {payload.period_label.strip()}")
        if payload.notes and payload.notes.strip():
            parts.append(payload.notes.strip())
        description = " | ".join(parts)

        entry = self.create_balanced_journal(
            entry_date=date.today(),
            description=description,
            reference_type=JournalReferenceType.PAYROLL_EXPENSE,
            reference_id=None,
            lines=[
                (expense_acct, amt, ZERO, recipient),
                (funding_acct, ZERO, amt, f"{label} ke {recipient}"),
            ],
            created_by=actor,
        )
        self.audit.log(
            actor=actor,
            action="PAYROLL_EXPENSE_RECORDED",
            entity_type="journal_entries",
            entity_id=entry.id,
            reason=description,
            after_data={
                "category": payload.category,
                "account_code": expense_code,
                "funding_account": funding_acct.code,
                "recipient_name": recipient,
                "amount": str(amt),
            },
        )
        return PayrollPaymentResponse(
            id=entry.id,
            journal_number=entry.journal_number,
            entry_date=entry.entry_date,
            category=payload.category,
            recipient_name=recipient,
            amount=amt,
            account_code=funding_acct.code,
            account_name=funding_acct.name,
            description=entry.description,
            created_at=entry.created_at,
        )

    def list_payroll_payments(self, actor: User, limit: int = 100) -> list[PayrollPaymentResponse]:
        """Daftar riwayat Gaji, Honor, & Uang Makan (Gaji & Honor disembunyikan untuk non-Manager/Owner)."""
        entries = self.db.scalars(
            select(JournalEntry)
            .where(JournalEntry.reference_type == JournalReferenceType.PAYROLL_EXPENSE)
            .order_by(JournalEntry.created_at.desc())
            .limit(limit)
        ).all()
        if not entries:
            return []

        acct_map = {a.id: a for a in self.list_coa()}
        can_view_salary = actor.role in (UserRole.MANAGER, UserRole.OWNER)

        result: list[PayrollPaymentResponse] = []
        for entry in entries:
            debit_line = next((ln for ln in entry.lines if ln.debit > ZERO), None)
            credit_line = next((ln for ln in entry.lines if ln.credit > ZERO), None)
            if debit_line is None or credit_line is None:
                continue
            exp_acct = acct_map.get(debit_line.account_id)
            fund_acct = acct_map.get(credit_line.account_id)
            if exp_acct is None or fund_acct is None:
                continue
            cat = PAYROLL_CODE_TO_CATEGORY.get(exp_acct.code)
            if cat is None:
                continue
            if not can_view_salary and cat in ("GAJI", "HONOR"):
                continue
            result.append(
                PayrollPaymentResponse(
                    id=entry.id,
                    journal_number=entry.journal_number,
                    entry_date=entry.entry_date,
                    category=cat,  # type: ignore[arg-type]
                    recipient_name=debit_line.memo or entry.description,
                    amount=Decimal(str(debit_line.debit)).quantize(Decimal("0.01")),
                    account_code=fund_acct.code,
                    account_name=fund_acct.name,
                    description=entry.description,
                    created_at=entry.created_at,
                )
            )
        return result

    def list_coa(self) -> list[ChartOfAccount]:
        return list(self.db.scalars(select(ChartOfAccount).order_by(ChartOfAccount.code)).all())

    def create_coa(self, payload: CoACreateRequest, actor: User) -> ChartOfAccount:
        existing = self.db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == payload.code.strip()))
        if existing is not None:
            raise ConflictError(f"Kode akun '{payload.code}' sudah digunakan.")
        acct = ChartOfAccount(
            code=payload.code.strip(),
            name=payload.name.strip(),
            account_type=payload.account_type,
            normal_balance=payload.normal_balance,
            parent_id=payload.parent_id,
            is_system_account=False,
            is_cash_or_bank=payload.is_cash_or_bank,
            opening_balance=payload.opening_balance,
            is_active=True,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(acct)
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="COA_CREATED",
            entity_type="chart_of_accounts",
            entity_id=acct.id,
            after_data={"code": acct.code, "name": acct.name, "type": acct.account_type.value},
        )
        return acct

    def update_opening_balance(
        self,
        account_id: uuid.UUID,
        opening_balance: Decimal,
        reason: str,
        actor: User,
    ) -> ChartOfAccount:
        acct = self.db.get(ChartOfAccount, account_id)
        if acct is None:
            raise NotFoundError("Akun CoA tidak ditemukan.")
        before = str(acct.opening_balance)
        acct.opening_balance = opening_balance
        acct.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="COA_OPENING_BALANCE_UPDATED",
            entity_type="chart_of_accounts",
            entity_id=acct.id,
            reason=reason,
            before_data={"opening_balance": before},
            after_data={"opening_balance": str(opening_balance)},
        )
        return acct

    def create_balanced_journal(
        self,
        *,
        entry_date: date,
        description: str,
        reference_type: JournalReferenceType,
        reference_id: uuid.UUID | None,
        lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]],
        created_by: User,
        is_reversal: bool = False,
        reversed_entry_id: uuid.UUID | None = None,
    ) -> JournalEntry:
        """Buat header + baris jurnal setelah validasi SUM(debit) == SUM(credit) > 0."""
        normalized_lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]] = []
        total_debit = ZERO
        total_credit = ZERO

        for account, debit, credit, memo in lines:
            d = Decimal(str(debit)).quantize(Decimal("0.01"))
            c = Decimal(str(credit)).quantize(Decimal("0.01"))
            if d == ZERO and c == ZERO:
                continue
            if d < ZERO or c < ZERO or (d > ZERO and c > ZERO):
                raise DomainError("Setiap baris jurnal wajib bernilai eksklusif debit > 0 atau credit > 0.")
            total_debit += d
            total_credit += c
            normalized_lines.append((account, d, c, memo))

        if len(normalized_lines) < 2:
            raise DomainError("Jurnal double-entry wajib memiliki minimal 2 baris (debit & kredit).")
        if total_debit <= ZERO or total_debit != total_credit:
            raise DomainError(
                f"Jurnal tidak seimbang: SUM(debit)={total_debit} != SUM(credit)={total_credit}."
            )

        node = NodeOrigin(settings.NODE_ORIGIN)
        entry = JournalEntry(
            journal_number=self.codes.journal_number(),
            entry_date=entry_date,
            description=description,
            reference_type=reference_type,
            reference_id=reference_id,
            is_reversal=is_reversal,
            reversed_entry_id=reversed_entry_id,
            is_posted=True,
            created_by_id=created_by.id,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(entry)
        self.db.flush()

        for account, debit, credit, memo in normalized_lines:
            self.db.add(
                JournalLine(
                    journal_entry_id=entry.id,
                    account_id=account.id,
                    debit=debit,
                    credit=credit,
                    memo=memo,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )
        self.db.flush()
        self.db.refresh(entry)
        return entry

    def post_nota_dp(
        self,
        *,
        dp_id: uuid.UUID,
        dp_number: str,
        amount: Decimal,
        cash_account: ChartOfAccount,
        actor: User,
        entry_date: date | None = None,
    ) -> JournalEntry:
        """Debit Kas/Bank/QRIS, Kredit Uang Muka Pelanggan (2-201)."""
        dp_liability = self.get_account_by_code("2-201")
        return self.create_balanced_journal(
            entry_date=entry_date or date.today(),
            description=f"Penerimaan Nota DP {dp_number}",
            reference_type=JournalReferenceType.NOTA_DP,
            reference_id=dp_id,
            lines=[
                (cash_account, amount, ZERO, f"DP masuk {dp_number}"),
                (dp_liability, ZERO, amount, f"Kewajiban DP {dp_number}"),
            ],
            created_by=actor,
        )

    def post_purchase_sparepart(
        self,
        *,
        invoice_id: uuid.UUID,
        invoice_number: str,
        total_inventory_cost: Decimal,
        credit_account: ChartOfAccount,
        actor: User,
        entry_date: date,
    ) -> JournalEntry:
        """Debit Persediaan Sparepart (1-301), Kredit Kas/Bank/QRIS atau Hutang Usaha (2-101)."""
        inv_acct = self.get_account_by_code("1-301")
        return self.create_balanced_journal(
            entry_date=entry_date,
            description=f"Faktur Beli Sparepart {invoice_number} (termasuk ongkir proporsional)",
            reference_type=JournalReferenceType.FAKTUR_BELI_SPAREPART,
            reference_id=invoice_id,
            lines=[
                (inv_acct, total_inventory_cost, ZERO, f"Persediaan {invoice_number}"),
                (credit_account, ZERO, total_inventory_cost, f"Pembayaran/Hutang {invoice_number}"),
            ],
            created_by=actor,
        )

    def post_purchase_operational(
        self,
        *,
        invoice_id: uuid.UUID,
        invoice_number: str,
        expense_debits: list[tuple[ChartOfAccount, Decimal, str]],
        credit_account: ChartOfAccount,
        actor: User,
        entry_date: date,
    ) -> JournalEntry:
        """Debit Beban Operasional (6-101..6-105), Kredit Kas/Bank/QRIS atau Hutang Usaha (2-101)."""
        total = sum((amt for _, amt, _ in expense_debits), ZERO)
        lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]] = [
            (acct, amt, ZERO, memo) for acct, amt, memo in expense_debits
        ]
        lines.append((credit_account, ZERO, total, f"Pembayaran/Hutang {invoice_number}"))
        return self.create_balanced_journal(
            entry_date=entry_date,
            description=f"Faktur Beli Operasional / Consumables {invoice_number}",
            reference_type=JournalReferenceType.FAKTUR_BELI_OPERASIONAL,
            reference_id=invoice_id,
            lines=lines,
            created_by=actor,
        )

    def post_sales_invoice(
        self,
        *,
        invoice_id: uuid.UUID,
        invoice_number: str,
        payment_debits: list[tuple[ChartOfAccount, Decimal, str]],
        dp_deducted: Decimal,
        service_revenue: Decimal,
        parts_revenue: Decimal,
        check_fee_revenue: Decimal,
        total_hpp: Decimal,
        actor: User,
        entry_date: date | None = None,
    ) -> JournalEntry:
        """Debit Kas/Piutang + DP + HPP; Kredit Pendapatan Jasa/Part/Cek + Persediaan."""
        lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]] = []

        for acct, amt, memo in payment_debits:
            if amt > ZERO:
                lines.append((acct, amt, ZERO, memo))

        if dp_deducted > ZERO:
            lines.append((self.get_account_by_code("2-201"), dp_deducted, ZERO, f"Auto-potong DP {invoice_number}"))

        if service_revenue > ZERO:
            lines.append((self.get_account_by_code("4-101"), ZERO, service_revenue, f"Jasa servis {invoice_number}"))

        if parts_revenue > ZERO:
            lines.append((self.get_account_by_code("4-102"), ZERO, parts_revenue, f"Sparepart {invoice_number}"))

        if check_fee_revenue > ZERO:
            lines.append((self.get_account_by_code("4-103"), ZERO, check_fee_revenue, f"Jasa cek {invoice_number}"))

        if total_hpp > ZERO:
            lines.append((self.get_account_by_code("5-101"), total_hpp, ZERO, f"HPP {invoice_number}"))
            lines.append((self.get_account_by_code("1-301"), ZERO, total_hpp, f"Pengurangan persediaan {invoice_number}"))

        return self.create_balanced_journal(
            entry_date=entry_date or date.today(),
            description=f"Pelunasan Faktur Jual {invoice_number}",
            reference_type=JournalReferenceType.FAKTUR_JUAL,
            reference_id=invoice_id,
            lines=lines,
            created_by=actor,
        )

    def post_cancel_dp_settlement(
        self,
        *,
        dp_id: uuid.UUID,
        dp_number: str,
        dp_amount: Decimal,
        refund_amount: Decimal,
        check_fee_amount: Decimal,
        refund_account: ChartOfAccount,
        actor: User,
        entry_date: date | None = None,
    ) -> JournalEntry:
        """Debit Uang Muka Pelanggan (2-201), Kredit Kas Refund + Pendapatan Jasa Cek (4-103)."""
        lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]] = [
            (self.get_account_by_code("2-201"), dp_amount, ZERO, f"Penyelesaian batal DP {dp_number}"),
        ]
        if refund_amount > ZERO:
            lines.append((refund_account, ZERO, refund_amount, f"Refund DP {dp_number}"))
        if check_fee_amount > ZERO:
            lines.append((self.get_account_by_code("4-103"), ZERO, check_fee_amount, f"Biaya cek dari DP {dp_number}"))

        return self.create_balanced_journal(
            entry_date=entry_date or date.today(),
            description=f"Batal Servis & Penyelesaian DP {dp_number}",
            reference_type=JournalReferenceType.BATAL_SERVIS_DP,
            reference_id=dp_id,
            lines=lines,
            created_by=actor,
        )

    def post_reversal_entry(
        self,
        *,
        original_entry_id: uuid.UUID,
        actor: User,
        reason: str,
        reference_id: uuid.UUID | None = None,
    ) -> JournalEntry:
        """Buat jurnal pembalik penuh (Reversal Entry) atas dokumen yang di-void."""
        original = self.db.get(JournalEntry, original_entry_id)
        if original is None:
            raise NotFoundError("Jurnal asal tidak ditemukan untuk pembalikan.")

        reversed_lines: list[tuple[ChartOfAccount, Decimal, Decimal, str | None]] = []
        for line in original.lines:
            acct = self.db.get(ChartOfAccount, line.account_id)
            if acct is None:
                continue
            reversed_lines.append((acct, line.credit, line.debit, f"REVERSAL: {line.memo or original.journal_number}"))

        return self.create_balanced_journal(
            entry_date=date.today(),
            description=f"Void/Reversal {original.journal_number}: {reason}",
            reference_type=JournalReferenceType.VOID_REVERSAL,
            reference_id=reference_id or original.reference_id,
            lines=reversed_lines,
            created_by=actor,
            is_reversal=True,
            reversed_entry_id=original.id,
        )

    def post_stock_opname_adjustment(
        self,
        *,
        opname_id: uuid.UUID,
        opname_number: str,
        net_adjustment_value: Decimal,
        actor: User,
    ) -> JournalEntry | None:
        """Penyesuaian nilai persediaan terhadap HPP atas hasil Stock Opname."""
        if net_adjustment_value == ZERO:
            return None
        inv_acct = self.get_account_by_code("1-301")
        cogs_acct = self.get_account_by_code("5-101")
        abs_val = abs(net_adjustment_value)
        if net_adjustment_value > ZERO:
            lines = [
                (inv_acct, abs_val, ZERO, f"Selisih lebih opname {opname_number}"),
                (cogs_acct, ZERO, abs_val, f"Koreksi HPP opname {opname_number}"),
            ]
        else:
            lines = [
                (cogs_acct, abs_val, ZERO, f"Selisih kurang opname {opname_number}"),
                (inv_acct, ZERO, abs_val, f"Penurunan persediaan opname {opname_number}"),
            ]
        return self.create_balanced_journal(
            entry_date=date.today(),
            description=f"Penyesuaian Stok Opname {opname_number}",
            reference_type=JournalReferenceType.STOCK_OPNAME,
            reference_id=opname_id,
            lines=lines,
            created_by=actor,
        )

    def _compute_account_balances(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        include_opening: bool = False,
    ) -> list[TrialBalanceRow]:
        accounts = self.list_coa()
        stmt = (
            select(
                JournalLine.account_id,
                func.coalesce(func.sum(JournalLine.debit), 0).label("sum_d"),
                func.coalesce(func.sum(JournalLine.credit), 0).label("sum_c"),
            )
            .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
            .where(JournalEntry.is_posted.is_(True))
        )
        if start_date is not None:
            stmt = stmt.where(JournalEntry.entry_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(JournalEntry.entry_date <= end_date)
        stmt = stmt.group_by(JournalLine.account_id)

        totals_map: dict[uuid.UUID, tuple[Decimal, Decimal]] = {
            row.account_id: (Decimal(str(row.sum_d)), Decimal(str(row.sum_c)))
            for row in self.db.execute(stmt).all()
        }

        rows: list[TrialBalanceRow] = []
        for acct in accounts:
            d, c = totals_map.get(acct.id, (ZERO, ZERO))
            opening = Decimal(str(acct.opening_balance)) if include_opening else ZERO
            if acct.normal_balance == NormalBalance.DEBIT:
                balance = opening + d - c
            else:
                balance = opening + c - d
            rows.append(
                TrialBalanceRow(
                    account_code=acct.code,
                    account_name=acct.name,
                    account_type=acct.account_type,
                    normal_balance=acct.normal_balance,
                    total_debit=d.quantize(Decimal("0.01")),
                    total_credit=c.quantize(Decimal("0.01")),
                    balance=balance.quantize(Decimal("0.01")),
                )
            )
        return rows

    def get_gross_margin_report(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> GrossMarginReportResponse:
        rows = self._compute_account_balances(start_date=start_date, end_date=end_date)
        by_code = {r.account_code: r.balance for r in rows}
        service_rev = by_code.get("4-101", ZERO)
        parts_rev = by_code.get("4-102", ZERO)
        check_rev = by_code.get("4-103", ZERO)
        total_rev = service_rev + parts_rev + check_rev
        total_cogs = sum((r.balance for r in rows if r.account_type == AccountType.COGS), ZERO)
        return GrossMarginReportResponse(
            start_date=start_date,
            end_date=end_date,
            service_revenue=service_rev,
            sparepart_revenue=parts_rev,
            check_fee_revenue=check_rev,
            total_revenue=total_rev,
            total_cogs=total_cogs,
            gross_profit=total_rev - total_cogs,
        )

    def get_income_statement(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> IncomeStatementResponse:
        rows = self._compute_account_balances(start_date=start_date, end_date=end_date)
        breakdown = [
            r for r in rows if r.account_type in (AccountType.REVENUE, AccountType.COGS, AccountType.EXPENSE)
        ]
        total_rev = sum((r.balance for r in breakdown if r.account_type == AccountType.REVENUE), ZERO)
        total_cogs = sum((r.balance for r in breakdown if r.account_type == AccountType.COGS), ZERO)
        total_exp = sum((r.balance for r in breakdown if r.account_type == AccountType.EXPENSE), ZERO)
        gross = total_rev - total_cogs
        return IncomeStatementResponse(
            start_date=start_date,
            end_date=end_date,
            total_revenue=total_rev,
            total_cogs=total_cogs,
            gross_profit=gross,
            total_operating_expense=total_exp,
            net_profit=gross - total_exp,
            breakdown=breakdown,
        )

    def get_cash_flow_report(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> CashFlowResponse:
        cash_codes = {
            a.code for a in self.db.scalars(select(ChartOfAccount).where(ChartOfAccount.is_cash_or_bank.is_(True))).all()
        }
        rows = [
            r
            for r in self._compute_account_balances(start_date=start_date, end_date=end_date)
            if r.account_code in cash_codes
        ]
        cash_in = sum((r.total_debit for r in rows), ZERO)
        cash_out = sum((r.total_credit for r in rows), ZERO)
        return CashFlowResponse(
            start_date=start_date,
            end_date=end_date,
            cash_in=cash_in,
            cash_out=cash_out,
            net_cash_flow=cash_in - cash_out,
            accounts=rows,
        )

    def get_balance_sheet(self, *, as_of_date: date | None = None) -> BalanceSheetResponse:
        cutoff = as_of_date or date.today()
        rows = self._compute_account_balances(end_date=cutoff, include_opening=True)
        total_assets = sum((r.balance for r in rows if r.account_type == AccountType.ASSET), ZERO)
        total_liabilities = sum((r.balance for r in rows if r.account_type == AccountType.LIABILITY), ZERO)
        total_equity = sum((r.balance for r in rows if r.account_type == AccountType.EQUITY), ZERO)

        rev = sum((r.balance for r in rows if r.account_type == AccountType.REVENUE), ZERO)
        cogs = sum((r.balance for r in rows if r.account_type == AccountType.COGS), ZERO)
        exp = sum((r.balance for r in rows if r.account_type == AccountType.EXPENSE), ZERO)
        net_profit = rev - cogs - exp

        bs_rows = [
            r for r in rows if r.account_type in (AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY)
        ]
        is_balanced = total_assets == (total_liabilities + total_equity + net_profit)
        return BalanceSheetResponse(
            as_of_date=cutoff,
            total_assets=total_assets,
            total_liabilities=total_liabilities,
            total_equity=total_equity,
            current_period_net_profit=net_profit,
            is_balanced=is_balanced,
            rows=bs_rows,
        )
