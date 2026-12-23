"""Model ORM Transaksi Pembelian, DP Auto-Potong, Faktur Jual, Split Payment, & Beban Rutin."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import MoneyType, SyncableEntityMixin, enum_column
from app.models.enums import (
    DocumentStatus,
    DPStatus,
    PaymentMethod,
    PurchaseInvoiceType,
    PurchaseOrderStatus,
    SalesInvoiceStatus,
    SalesItemType,
)

if TYPE_CHECKING:
    from app.models.accounting import ChartOfAccount, JournalEntry
    from app.models.inventory import Item
    from app.models.master_data import Customer, Supplier
    from app.models.service_tickets import ServiceTicket, TicketPartRequest, TicketPartUsage
    from app.models.users import User


class PurchaseOrder(SyncableEntityMixin, Base):
    """Draf/Pesanan pembelian otomatis dari approval SPV+ atas Request Part."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'ORDERED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')",
            name="valid_po_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    po_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    ticket_part_request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "ticket_part_requests.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_purchase_orders_part_request",
        ),
        nullable=True,
        index=True,
    )
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[PurchaseOrderStatus] = mapped_column(
        enum_column(PurchaseOrderStatus, length=24),
        nullable=False,
        default=PurchaseOrderStatus.DRAFT,
        server_default="DRAFT",
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    supplier: Mapped["Supplier | None"] = relationship("Supplier", back_populates="purchase_orders")
    approved_by: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by_id])
    ticket_part_request: Mapped["TicketPartRequest | None"] = relationship(
        "TicketPartRequest",
        foreign_keys=[ticket_part_request_id],
        post_update=True,
    )
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        "PurchaseOrderItem",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PurchaseOrderItem(SyncableEntityMixin, Base):
    """Baris item pada Purchase Order."""

    __tablename__ = "purchase_order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("estimated_unit_cost >= 0", name="non_negative_cost"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    estimated_unit_cost: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")

    purchase_order: Mapped["PurchaseOrder"] = relationship("PurchaseOrder", back_populates="items")
    item: Mapped["Item | None"] = relationship("Item", foreign_keys=[item_id])


class PurchaseInvoice(SyncableEntityMixin, Base):
    """Faktur Beli Sparepart (Persediaan + ongkir proporsional) atau Beban Operasional."""

    __tablename__ = "purchase_invoices"
    __table_args__ = (
        CheckConstraint(
            "invoice_type IN ('SPAREPART_INVENTORY', 'OPERATIONAL_EXPENSE')",
            name="valid_invoice_type",
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS', 'CREDIT_AP')",
            name="valid_payment_method",
        ),
        CheckConstraint("status IN ('POSTED', 'VOIDED')", name="valid_document_status"),
        CheckConstraint(
            "subtotal >= 0 AND shipping_cost >= 0 AND total_amount >= 0",
            name="non_negative_amounts",
        ),
        CheckConstraint(
            "status <> 'VOIDED' OR (void_reason IS NOT NULL AND length(trim(void_reason)) > 0)",
            name="void_requires_reason",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    invoice_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    supplier_invoice_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_type: Mapped[PurchaseInvoiceType] = mapped_column(
        enum_column(PurchaseInvoiceType, length=24),
        nullable=False,
        index=True,
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=True,
    )
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[PaymentMethod] = mapped_column(
        enum_column(PaymentMethod, length=20),
        nullable=False,
    )
    credit_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    subtotal: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    shipping_cost: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    status: Mapped[DocumentStatus] = mapped_column(
        enum_column(DocumentStatus, length=12),
        nullable=False,
        default=DocumentStatus.POSTED,
        server_default="POSTED",
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    voided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    void_journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    supplier: Mapped["Supplier | None"] = relationship("Supplier", back_populates="purchase_invoices")
    purchase_order: Mapped["PurchaseOrder | None"] = relationship("PurchaseOrder", foreign_keys=[purchase_order_id])
    credit_account: Mapped["ChartOfAccount"] = relationship("ChartOfAccount", foreign_keys=[credit_account_id])
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])
    voided_by: Mapped["User | None"] = relationship("User", foreign_keys=[voided_by_id])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[journal_entry_id])
    void_journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[void_journal_entry_id])
    items: Mapped[list["PurchaseInvoiceItem"]] = relationship(
        "PurchaseInvoiceItem",
        back_populates="purchase_invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PurchaseInvoiceItem(SyncableEntityMixin, Base):
    """Baris detail Faktur Beli dengan alokasi ongkir proporsional ke HPP unit."""

    __tablename__ = "purchase_invoice_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint(
            "unit_price >= 0 AND allocated_shipping >= 0 AND effective_unit_hpp >= 0 AND line_total >= 0",
            name="non_negative_costs",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    purchase_invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    allocated_shipping: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    effective_unit_hpp: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    line_total: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    expense_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )

    purchase_invoice: Mapped["PurchaseInvoice"] = relationship("PurchaseInvoice", back_populates="items")
    item: Mapped["Item"] = relationship("Item", foreign_keys=[item_id])
    expense_account: Mapped["ChartOfAccount | None"] = relationship("ChartOfAccount", foreign_keys=[expense_account_id])


class DownPaymentNote(SyncableEntityMixin, Base):
    """Nota DP (Uang Muka Pelanggan — Kewajiban Sementara hingga Faktur Jual / Batal Servis)."""

    __tablename__ = "down_payment_notes"
    __table_args__ = (
        CheckConstraint("amount > 0", name="positive_dp_amount"),
        CheckConstraint(
            "refund_amount >= 0 AND check_fee_amount >= 0 AND (refund_amount + check_fee_amount) <= amount",
            name="valid_dp_settlement_amounts",
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS')",
            name="valid_dp_payment_method",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'APPLIED', 'REFUNDED_FULL', 'PARTIAL_CHECK_FEE', 'FORFEITED_CHECK_FEE', 'VOIDED')",
            name="valid_dp_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    dp_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    payment_method: Mapped[PaymentMethod] = mapped_column(
        enum_column(PaymentMethod, length=20),
        nullable=False,
    )
    cash_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[DPStatus] = mapped_column(
        enum_column(DPStatus, length=24),
        nullable=False,
        default=DPStatus.ACTIVE,
        server_default="ACTIVE",
        index=True,
    )
    applied_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "sales_invoices.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_dp_notes_applied_invoice",
        ),
        nullable=True,
    )
    refund_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    check_fee_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    settlement_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    settlement_journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    ticket: Mapped["ServiceTicket"] = relationship("ServiceTicket", back_populates="down_payments")
    customer: Mapped["Customer"] = relationship("Customer", foreign_keys=[customer_id])
    cash_account: Mapped["ChartOfAccount"] = relationship("ChartOfAccount", foreign_keys=[cash_account_id])
    applied_invoice: Mapped["SalesInvoice | None"] = relationship(
        "SalesInvoice",
        foreign_keys=[applied_invoice_id],
        post_update=True,
    )
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[journal_entry_id])
    settlement_journal_entry: Mapped["JournalEntry | None"] = relationship(
        "JournalEntry",
        foreign_keys=[settlement_journal_entry_id],
    )
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])


class SalesInvoice(SyncableEntityMixin, Base):
    """Faktur Jual Servis/Sparepart dengan Auto-Potong DP, Split Payment, Piutang, & QR Garansi."""

    __tablename__ = "sales_invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('UNPAID', 'PARTIAL', 'PAID', 'VOIDED')",
            name="valid_sales_invoice_status",
        ),
        CheckConstraint(
            "service_subtotal >= 0 AND parts_subtotal >= 0 AND discount_amount >= 0 "
            "AND grand_total >= 0 AND dp_deducted_amount >= 0 AND net_payable_amount >= 0 "
            "AND paid_amount >= 0 AND receivable_amount >= 0 AND total_hpp >= 0",
            name="non_negative_amounts",
        ),
        CheckConstraint(
            "status <> 'VOIDED' OR (void_reason IS NOT NULL AND length(trim(void_reason)) > 0)",
            name="void_requires_reason",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    invoice_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    warranty_qr_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    service_subtotal: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    parts_subtotal: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    discount_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    grand_total: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    dp_deducted_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    net_payable_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    paid_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    receivable_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_hpp: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    # Wajib ikut tercetak di faktur jika tiket diselesaikan via Interupsi Selesai
    interruption_reason_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[SalesInvoiceStatus] = mapped_column(
        enum_column(SalesInvoiceStatus, length=12),
        nullable=False,
        default=SalesInvoiceStatus.PAID,
        server_default="PAID",
        index=True,
    )
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    voided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    void_journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    ticket: Mapped["ServiceTicket | None"] = relationship(
        "ServiceTicket",
        back_populates="sales_invoices",
        foreign_keys=[ticket_id],
    )
    customer: Mapped["Customer"] = relationship("Customer", back_populates="sales_invoices")
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])
    voided_by: Mapped["User | None"] = relationship("User", foreign_keys=[voided_by_id])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[journal_entry_id])
    void_journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[void_journal_entry_id])
    items: Mapped[list["SalesInvoiceItem"]] = relationship(
        "SalesInvoiceItem",
        back_populates="sales_invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    payment_splits: Mapped[list["PaymentSplit"]] = relationship(
        "PaymentSplit",
        back_populates="sales_invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class SalesInvoiceItem(SyncableEntityMixin, Base):
    """Baris jasa/sparepart pada Faktur Jual beserta durasi & kedaluwarsa garansi (7/30/90 hari)."""

    __tablename__ = "sales_invoice_items"
    __table_args__ = (
        CheckConstraint("item_type IN ('SERVICE_FEE', 'SPAREPART', 'CHECK_FEE')", name="valid_sales_item_type"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint(
            "unit_price >= 0 AND unit_hpp >= 0 AND line_total >= 0",
            name="non_negative_prices",
        ),
        CheckConstraint("warranty_days IN (0, 7, 30, 90)", name="valid_warranty_days"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    sales_invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_type: Mapped[SalesItemType] = mapped_column(
        enum_column(SalesItemType, length=16),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    ticket_part_usage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ticket_part_usages.id", ondelete="RESTRICT"),
        nullable=True,
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    unit_hpp: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    line_total: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    warranty_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    sales_invoice: Mapped["SalesInvoice"] = relationship("SalesInvoice", back_populates="items")
    item: Mapped["Item | None"] = relationship("Item", foreign_keys=[item_id])
    ticket_part_usage: Mapped["TicketPartUsage | None"] = relationship(
        "TicketPartUsage",
        foreign_keys=[ticket_part_usage_id],
    )


class PaymentSplit(SyncableEntityMixin, Base):
    """Dukungan pembayaran campuran (Tunai + QRIS/Transfer) maupun Piutang Usaha korporat."""

    __tablename__ = "payment_splits"
    __table_args__ = (
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS', 'RECEIVABLE_AR')",
            name="valid_split_method",
        ),
        CheckConstraint("amount > 0", name="positive_split_amount"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    sales_invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        enum_column(PaymentMethod, length=20),
        nullable=False,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    sales_invoice: Mapped["SalesInvoice"] = relationship("SalesInvoice", back_populates="payment_splits")
    account: Mapped["ChartOfAccount"] = relationship("ChartOfAccount", foreign_keys=[account_id])
    received_by: Mapped["User"] = relationship("User", foreign_keys=[received_by_id])


class RecurringExpenseSchedule(SyncableEntityMixin, Base):
    """Jadwal beban operasional rutin bulanan (WiFi, listrik, air, sewa) dengan pengingat H-3."""

    __tablename__ = "recurring_expense_schedules"
    __table_args__ = (
        CheckConstraint("due_day_of_month >= 1 AND due_day_of_month <= 28", name="valid_due_day"),
        CheckConstraint("reminder_days_before >= 0 AND reminder_days_before <= 14", name="valid_reminder_days"),
        CheckConstraint("estimated_amount >= 0", name="non_negative_estimate"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    due_day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    reminder_days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    estimated_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    expense_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    last_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_paid_period: Mapped[str | None] = mapped_column(String(7), nullable=True)  # format YYYY-MM
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    item: Mapped["Item"] = relationship("Item", foreign_keys=[item_id])
    expense_account: Mapped["ChartOfAccount"] = relationship("ChartOfAccount", foreign_keys=[expense_account_id])
