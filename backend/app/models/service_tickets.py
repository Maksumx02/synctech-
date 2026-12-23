"""Model ORM Tiket Servis (Barang Servis nilai Rp 0), Request Part, & Pemakaian Part."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import AppendOnlySyncMixin, JSONBType, MoneyType, SyncableEntityMixin, enum_column
from app.models.enums import PartRequestStatus, PartUsageStatus, TicketStatus, TicketType

if TYPE_CHECKING:
    from app.models.inventory import Item, SparepartUnitQR
    from app.models.master_data import Customer, CustomerDevice, MasterBrand, MasterCategory, MasterDeviceType
    from app.models.transactions import DownPaymentNote, PurchaseOrder, SalesInvoice
    from app.models.users import User


class ServiceTicket(SyncableEntityMixin, Base):
    """Tiket servis barang titipan pelanggan (aset Rp 0 di neraca toko)."""

    __tablename__ = "service_tickets"
    __table_args__ = (
        CheckConstraint(
            "ticket_type IN ('REGULER', 'GARANSI_RMA')",
            name="valid_ticket_type",
        ),
        CheckConstraint(
            "status IN ('MASUK', 'DIKERJAKAN', 'DIAGNOSA', 'MENUNGGU_PART', "
            "'PERBAIKAN', 'RUNNING_TEST', 'SELESAI', 'LUNAS', 'BATAL')",
            name="valid_ticket_status",
        ),
        # SOP Gatekeeper Level DB: Running Test wajib punya parameter diagnosa lengkap
        CheckConstraint(
            "status <> 'RUNNING_TEST' OR ("
            "diagnosis_damage IS NOT NULL AND length(trim(diagnosis_damage)) > 0 AND "
            "diagnosis_action IS NOT NULL AND length(trim(diagnosis_action)) > 0 AND "
            "diagnosis_ic_location IS NOT NULL AND length(trim(diagnosis_ic_location)) > 0)",
            name="sop_running_test_requires_diagnosis",
        ),
        # Interupsi Selesai (Customer Urgent) wajib alasan yang tercatat
        CheckConstraint(
            "NOT is_interrupted_finish OR ("
            "interruption_reason IS NOT NULL AND length(trim(interruption_reason)) > 0)",
            name="interrupted_finish_requires_reason",
        ),
        # Klaim Garansi (RMA) wajib mereferensi Faktur Jual asal
        CheckConstraint(
            "ticket_type <> 'GARANSI_RMA' OR parent_sales_invoice_id IS NOT NULL",
            name="rma_requires_parent_invoice",
        ),
        CheckConstraint("estimated_service_fee >= 0 AND estimated_part_cost >= 0", name="non_negative_estimates"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    ticket_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    # Token kriptografis acak untuk URL publik /track/{kode_qr_publik}
    public_qr_token: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    unit_qr_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    receipt_qr_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)

    ticket_type: Mapped[TicketType] = mapped_column(
        enum_column(TicketType, length=16),
        nullable=False,
        default=TicketType.REGULER,
        server_default="REGULER",
        index=True,
    )
    parent_sales_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "sales_invoices.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_service_tickets_parent_sales_invoice",
        ),
        nullable=True,
        index=True,
    )
    is_under_warranty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    received_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # Null saat baru MASUK (bursa antrean terbuka), terisi saat teknisi self-assign
    technician_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Identitas perangkat pelanggan (nilai aset Rp 0)
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_devices.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    device_type_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_device_types.id", ondelete="RESTRICT"),
        nullable=True,
    )
    unit_left_at_shop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    brand_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_brands.id", ondelete="RESTRICT"),
        nullable=False,
    )
    device_model: Mapped[str] = mapped_column(String(120), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    accessories_included: Mapped[str | None] = mapped_column(Text, nullable=True)
    initial_complaint: Mapped[str] = mapped_column(Text, nullable=False)
    physical_condition_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[TicketStatus] = mapped_column(
        enum_column(TicketStatus, length=20),
        nullable=False,
        default=TicketStatus.MASUK,
        server_default="MASUK",
        index=True,
    )

    # Parameter diagnosa motherboard (wajib sebelum masuk RUNNING_TEST)
    diagnosis_damage: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagnosis_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagnosis_ic_location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    diagnosis_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagnosed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Estimasi & konfirmasi pelanggan
    estimated_duration: Mapped[str | None] = mapped_column(String(80), nullable=True)
    estimated_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    estimated_service_fee: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    estimated_part_cost: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    customer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Running Test & Interupsi Selesai (Customer Urgent)
    running_test_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    running_test_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    running_test_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_interrupted_finish: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    interruption_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    interrupted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    # Penyelesaian / Pembatalan
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    customer: Mapped["Customer"] = relationship("Customer", back_populates="tickets")
    device: Mapped["CustomerDevice | None"] = relationship("CustomerDevice", back_populates="tickets", lazy="selectin")
    device_type: Mapped["MasterDeviceType | None"] = relationship("MasterDeviceType", foreign_keys=[device_type_id], lazy="selectin")
    brand: Mapped["MasterBrand"] = relationship("MasterBrand", foreign_keys=[brand_id])

    @property
    def device_code(self) -> str | None:
        return self.device.device_code if self.device else None

    @property
    def asset_label(self) -> str | None:
        return self.device.asset_label if self.device else None

    @property
    def device_type_name(self) -> str | None:
        return self.device_type.name if self.device_type else None
    received_by: Mapped["User"] = relationship("User", foreign_keys=[received_by_id])
    technician: Mapped["User | None"] = relationship("User", foreign_keys=[technician_id])
    interrupted_by: Mapped["User | None"] = relationship("User", foreign_keys=[interrupted_by_id])
    parent_sales_invoice: Mapped["SalesInvoice | None"] = relationship(
        "SalesInvoice",
        foreign_keys=[parent_sales_invoice_id],
        post_update=True,
    )
    part_requests: Mapped[list["TicketPartRequest"]] = relationship(
        "TicketPartRequest",
        back_populates="ticket",
        lazy="select",
    )
    part_usages: Mapped[list["TicketPartUsage"]] = relationship(
        "TicketPartUsage",
        back_populates="ticket",
        lazy="select",
    )
    down_payments: Mapped[list["DownPaymentNote"]] = relationship(
        "DownPaymentNote",
        back_populates="ticket",
        lazy="select",
    )
    sales_invoices: Mapped[list["SalesInvoice"]] = relationship(
        "SalesInvoice",
        back_populates="ticket",
        foreign_keys="SalesInvoice.ticket_id",
        lazy="select",
    )
    status_histories: Mapped[list["TicketStatusHistory"]] = relationship(
        "TicketStatusHistory",
        back_populates="ticket",
        order_by="TicketStatusHistory.changed_at.asc()",
        lazy="select",
    )


class TicketStatusHistory(AppendOnlySyncMixin, Base):
    """Riwayat perubahan status tiket servis (kronologis & append-only, terinspirasi service-track)."""

    __tablename__ = "ticket_status_histories"
    __table_args__ = (
        CheckConstraint(
            "to_status IN ('MASUK', 'DIKERJAKAN', 'DIAGNOSA', 'MENUNGGU_PART', "
            "'PERBAIKAN', 'RUNNING_TEST', 'SELESAI', 'LUNAS', 'BATAL')",
            name="valid_to_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[TicketStatus | None] = mapped_column(
        enum_column(TicketStatus, length=20),
        nullable=True,
    )
    to_status: Mapped[TicketStatus] = mapped_column(
        enum_column(TicketStatus, length=20),
        nullable=False,
        index=True,
    )
    changed_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    ticket: Mapped["ServiceTicket"] = relationship("ServiceTicket", back_populates="status_histories")
    changed_by: Mapped["User"] = relationship("User", foreign_keys=[changed_by_id], lazy="selectin")


class TicketPartRequest(SyncableEntityMixin, Base):
    """Pengajuan sparepart dari teknisi (parameter terkunci dipilih di sini, bukan di penerimaan unit)."""

    __tablename__ = "ticket_part_requests"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("estimated_sell_price >= 0", name="non_negative_estimate"),
        CheckConstraint(
            "status IN ('REQUESTED', 'CUSTOMER_CONFIRMED', 'APPROVED_SPV', 'REJECTED', "
            "'PO_CREATED', 'RECEIVED', 'CANCELLED')",
            name="valid_request_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    requested_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_brands.id", ondelete="RESTRICT"),
        nullable=True,
    )
    series_spec: Mapped[str] = mapped_column(String(160), nullable=False)
    locked_params: Mapped[dict[str, str]] = mapped_column(JSONBType, nullable=False, default=dict)
    standardized_part_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    estimated_sell_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    status: Mapped[PartRequestStatus] = mapped_column(
        enum_column(PartRequestStatus, length=24),
        nullable=False,
        default=PartRequestStatus.REQUESTED,
        server_default="REQUESTED",
        index=True,
    )
    customer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    ticket: Mapped["ServiceTicket"] = relationship("ServiceTicket", back_populates="part_requests")
    requested_by: Mapped["User"] = relationship("User", foreign_keys=[requested_by_id])
    approved_by: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by_id])
    item: Mapped["Item | None"] = relationship("Item", foreign_keys=[item_id])
    category: Mapped["MasterCategory"] = relationship("MasterCategory", foreign_keys=[category_id])
    brand: Mapped["MasterBrand | None"] = relationship("MasterBrand", foreign_keys=[brand_id])
    purchase_order: Mapped["PurchaseOrder | None"] = relationship(
        "PurchaseOrder",
        foreign_keys=[purchase_order_id],
        post_update=True,
    )


class TicketPartUsage(SyncableEntityMixin, Base):
    """Pemakaian/reservasi sparepart pada tiket (mendukung Unreserve sebelum Faktur Jual terbit)."""

    __tablename__ = "ticket_part_usages"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("unit_hpp_snapshot >= 0 AND unit_sell_price >= 0", name="non_negative_prices"),
        CheckConstraint("warranty_days IN (0, 7, 30, 90)", name="valid_warranty_days"),
        CheckConstraint(
            "usage_status IN ('RESERVED', 'INSTALLED', 'UNRESERVED', 'INVOICED')",
            name="valid_usage_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sparepart_unit_qr_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sparepart_unit_qrs.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    unit_hpp_snapshot: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    unit_sell_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    usage_status: Mapped[PartUsageStatus] = mapped_column(
        enum_column(PartUsageStatus, length=16),
        nullable=False,
        default=PartUsageStatus.RESERVED,
        server_default="RESERVED",
        index=True,
    )
    reserved_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    unreserved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    unreserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unreserve_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    ticket: Mapped["ServiceTicket"] = relationship("ServiceTicket", back_populates="part_usages")
    item: Mapped["Item"] = relationship("Item", foreign_keys=[item_id])
    sparepart_unit_qr: Mapped["SparepartUnitQR | None"] = relationship(
        "SparepartUnitQR",
        foreign_keys=[sparepart_unit_qr_id],
    )
    reserved_by: Mapped["User"] = relationship("User", foreign_keys=[reserved_by_id])
    unreserved_by: Mapped["User | None"] = relationship("User", foreign_keys=[unreserved_by_id])
