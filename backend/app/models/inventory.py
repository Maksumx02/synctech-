"""Model ORM Inventaris: Items (3 Entitas), QR Unit Sparepart, Stock Ledger Append-Only, & Opname."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import (
    AppendOnlySyncMixin,
    JSONBType,
    MoneyType,
    SyncableEntityMixin,
    enum_column,
)
from app.models.enums import (
    ItemEntityType,
    OperationalSubType,
    SparepartQRStatus,
    StockMovementType,
    StockOpnameStatus,
)

if TYPE_CHECKING:
    from app.models.accounting import ChartOfAccount, JournalEntry
    from app.models.master_data import CategoryParameterDefinition, MasterBrand, MasterCategory
    from app.models.service_tickets import ServiceTicket
    from app.models.transactions import PurchaseInvoiceItem, PurchaseOrder
    from app.models.users import User


class Item(SyncableEntityMixin, Base):
    """Master barang mencakup 3 entitas: Barang Dagang, Operasional, & Servis."""

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('BARANG_DAGANG', 'BARANG_OPERASIONAL', 'BARANG_SERVIS')",
            name="valid_entity_type",
        ),
        CheckConstraint(
            "operational_subtype IS NULL OR operational_subtype IN ('RUTIN_BULANAN', 'CONSUMABLE')",
            name="valid_operational_subtype",
        ),
        CheckConstraint(
            "(entity_type = 'BARANG_OPERASIONAL' AND operational_subtype IS NOT NULL) "
            "OR (entity_type <> 'BARANG_OPERASIONAL' AND operational_subtype IS NULL)",
            name="operational_subtype_matches_entity",
        ),
        CheckConstraint("hpp_average >= 0", name="non_negative_hpp"),
        CheckConstraint("default_sell_price >= 0", name="non_negative_sell_price"),
        CheckConstraint(
            "default_warranty_days IN (0, 7, 30, 90)",
            name="valid_warranty_days",
        ),
        CheckConstraint(
            "stock_on_hand >= 0 AND stock_reserved >= 0 AND stock_reserved <= stock_on_hand",
            name="valid_stock_quantities",
        ),
        CheckConstraint(
            "entity_type = 'BARANG_DAGANG' OR (stock_on_hand = 0 AND stock_reserved = 0)",
            name="non_inventory_zero_stock",
        ),
        CheckConstraint(
            "entity_type <> 'BARANG_SERVIS' OR hpp_average = 0",
            name="service_item_zero_hpp",
        ),
        CheckConstraint("min_stock_alert >= 0", name="non_negative_min_stock"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    sku: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    entity_type: Mapped[ItemEntityType] = mapped_column(
        enum_column(ItemEntityType, length=24),
        nullable=False,
        index=True,
    )
    operational_subtype: Mapped[OperationalSubType | None] = mapped_column(
        enum_column(OperationalSubType, length=20),
        nullable=True,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_brands.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    series_spec: Mapped[str] = mapped_column(String(160), nullable=False)
    locked_params: Mapped[dict[str, str]] = mapped_column(JSONBType, nullable=False, default=dict)
    standardized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="pcs", server_default="pcs")
    hpp_average: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    default_sell_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    default_warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    stock_on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    stock_reserved: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    min_stock_alert: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    default_expense_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    category: Mapped["MasterCategory"] = relationship("MasterCategory", back_populates="items")
    brand: Mapped["MasterBrand | None"] = relationship("MasterBrand", back_populates="items")
    default_expense_account: Mapped["ChartOfAccount | None"] = relationship(
        "ChartOfAccount",
        foreign_keys=[default_expense_account_id],
    )
    unit_qrs: Mapped[list["SparepartUnitQR"]] = relationship(
        "SparepartUnitQR",
        back_populates="item",
        lazy="select",
    )
    stock_movements: Mapped[list["StockMovement"]] = relationship(
        "StockMovement",
        back_populates="item",
        lazy="select",
    )

    @property
    def stock_available(self) -> int:
        """Stok fisik gudang yang belum di-reserve ke tiket."""
        return max(0, self.stock_on_hand - self.stock_reserved)

    @staticmethod
    def build_standardized_name(
        *,
        category_name: str,
        series_spec: str,
        brand_name: str | None = None,
        locked_params: Mapping[str, str] | None = None,
        param_definitions: Sequence["CategoryParameterDefinition | Mapping[str, Any]"] | None = None,
    ) -> str:
        """Bentuk nama barang baku sesuai Blueprint Sec 2.1.

        Format: [Kategori] + [Merk] + [Seri/Spek] + [Parameter 1] + [Parameter 2]
        Contoh: "Keyboard Asus X441 Tanam +Backlit (Sudah Pasang)"
        """
        parts: list[str] = [category_name.strip()]
        if brand_name and brand_name.strip() and brand_name.strip().lower() != "universal":
            parts.append(brand_name.strip())
        if series_spec and series_spec.strip():
            parts.append(series_spec.strip())

        if locked_params:
            if param_definitions:
                ordered_defs = sorted(
                    param_definitions,
                    key=lambda d: d["param_order"] if isinstance(d, Mapping) else d.param_order,
                )
                for definition in ordered_defs:
                    if isinstance(definition, Mapping):
                        name = str(definition["param_name"])
                        template = str(definition.get("format_template") or "{value}")
                    else:
                        name = definition.param_name
                        template = definition.format_template or "{value}"
                    value = locked_params.get(name)
                    if value is not None and str(value).strip():
                        parts.append(template.format(value=str(value).strip()))
            else:
                for value in locked_params.values():
                    if value is not None and str(value).strip():
                        parts.append(str(value).strip())

        return " ".join(segment for segment in parts if segment)


class SparepartUnitQR(SyncableEntityMixin, Base):
    """QR unik per unit fisik sparepart (auto-terbit saat SPV ACC / penerimaan barang)."""

    __tablename__ = "sparepart_unit_qrs"
    __table_args__ = (
        CheckConstraint("unit_hpp >= 0", name="non_negative_unit_hpp"),
        CheckConstraint(
            "status IN ('ORDERED', 'AVAILABLE', 'RESERVED', 'INSTALLED', 'RETURNED_TO_STOCK', 'DEFECTIVE')",
            name="valid_qr_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    qr_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    purchase_invoice_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_invoice_items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    unit_hpp: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    status: Mapped[SparepartQRStatus] = mapped_column(
        enum_column(SparepartQRStatus, length=24),
        nullable=False,
        default=SparepartQRStatus.ORDERED,
        server_default="ORDERED",
        index=True,
    )
    current_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_tickets.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    item: Mapped["Item"] = relationship("Item", back_populates="unit_qrs")
    purchase_order: Mapped["PurchaseOrder | None"] = relationship("PurchaseOrder", foreign_keys=[purchase_order_id])
    purchase_invoice_item: Mapped["PurchaseInvoiceItem | None"] = relationship(
        "PurchaseInvoiceItem",
        foreign_keys=[purchase_invoice_item_id],
    )
    current_ticket: Mapped["ServiceTicket | None"] = relationship("ServiceTicket", foreign_keys=[current_ticket_id])


class StockMovement(AppendOnlySyncMixin, Base):
    """Mutasi stok append-only (sinkronisasi aman PC <-> Gateway tanpa lost update)."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('PURCHASE_IN', 'RESERVE_TO_TICKET', 'UNRESERVE_TO_STOCK', "
            "'SALE_OUT', 'VOID_RESTORE', 'OPNAME_ADJUSTMENT', 'RMA_REPLACEMENT')",
            name="valid_movement_type",
        ),
        CheckConstraint("qty_delta <> 0 OR reserved_delta <> 0", name="non_zero_movement"),
        CheckConstraint("unit_cost_hpp >= 0", name="non_negative_unit_cost"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    movement_type: Mapped[StockMovementType] = mapped_column(
        enum_column(StockMovementType, length=24),
        nullable=False,
        index=True,
    )
    qty_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    reserved_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    unit_cost_hpp: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    reference_type: Mapped[str] = mapped_column(String(48), nullable=False)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    item: Mapped["Item"] = relationship("Item", back_populates="stock_movements")
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])


class StockOpname(SyncableEntityMixin, Base):
    """Sesi stok opname gudang dengan mekanisme approval Manager."""

    __tablename__ = "stock_opnames"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')",
            name="valid_opname_status",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    opname_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    status: Mapped[StockOpnameStatus] = mapped_column(
        enum_column(StockOpnameStatus, length=16),
        nullable=False,
        default=StockOpnameStatus.DRAFT,
        server_default="DRAFT",
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])
    approved_by: Mapped["User | None"] = relationship("User", foreign_keys=[approved_by_id])
    journal_entry: Mapped["JournalEntry | None"] = relationship("JournalEntry", foreign_keys=[journal_entry_id])
    lines: Mapped[list["StockOpnameLine"]] = relationship(
        "StockOpnameLine",
        back_populates="opname",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class StockOpnameLine(SyncableEntityMixin, Base):
    """Detail hitung fisik per item dalam sesi stok opname."""

    __tablename__ = "stock_opname_lines"
    __table_args__ = (
        UniqueConstraint("opname_id", "item_id", name="uq_opname_item"),
        CheckConstraint("system_qty >= 0 AND physical_qty >= 0", name="non_negative_qty"),
        CheckConstraint("unit_hpp_snapshot >= 0", name="non_negative_unit_hpp"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    opname_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stock_opnames.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    system_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    physical_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_hpp_snapshot: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    opname: Mapped["StockOpname"] = relationship("StockOpname", back_populates="lines")
    item: Mapped["Item"] = relationship("Item")
