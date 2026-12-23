"""Model ORM Master Data terkunci (Merk, Kategori, Parameter Terkunci, Pelanggan, Supplier)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import JSONBType, MoneyType, SyncableEntityMixin, enum_column
from app.models.enums import ItemEntityType, OperationalSubType

if TYPE_CHECKING:
    from app.models.inventory import Item
    from app.models.service_tickets import ServiceTicket
    from app.models.transactions import PurchaseInvoice, PurchaseOrder, SalesInvoice
    from app.models.users import User


class MasterBrand(SyncableEntityMixin, Base):
    """Master merk terkunci (hanya SPV+ yang berhak menambah untuk mencegah duplikasi)."""

    __tablename__ = "master_brands"
    __table_args__ = (
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    created_by: Mapped["User | None"] = relationship("User", foreign_keys=[created_by_id])
    items: Mapped[list["Item"]] = relationship("Item", back_populates="brand", lazy="select")


class MasterCategory(SyncableEntityMixin, Base):
    """Master kategori barang terkunci dengan klasifikasi 3 entitas (Blueprint Sec 2)."""

    __tablename__ = "master_categories"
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
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    entity_type: Mapped[ItemEntityType] = mapped_column(
        enum_column(ItemEntityType, length=24),
        nullable=False,
        index=True,
    )
    operational_subtype: Mapped[OperationalSubType | None] = mapped_column(
        enum_column(OperationalSubType, length=20),
        nullable=True,
    )
    is_sparepart: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    created_by: Mapped["User | None"] = relationship("User", foreign_keys=[created_by_id])
    parameter_definitions: Mapped[list["CategoryParameterDefinition"]] = relationship(
        "CategoryParameterDefinition",
        back_populates="category",
        order_by="CategoryParameterDefinition.param_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    items: Mapped[list["Item"]] = relationship("Item", back_populates="category", lazy="select")


class CategoryParameterDefinition(SyncableEntityMixin, Base):
    """Definisi parameter terkunci khusus kategori sparepart (mis. Fitur, Status Keyboard)."""

    __tablename__ = "category_parameter_definitions"
    __table_args__ = (
        UniqueConstraint("category_id", "param_order", name="uq_cat_param_order"),
        CheckConstraint("param_order >= 1", name="positive_param_order"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    param_order: Mapped[int] = mapped_column(Integer, nullable=False)
    param_name: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed_values: Mapped[list[str]] = mapped_column(JSONBType, nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    format_template: Mapped[str] = mapped_column(String(40), nullable=False, default="{value}", server_default="{value}")

    category: Mapped["MasterCategory"] = relationship(
        "MasterCategory",
        back_populates="parameter_definitions",
    )


class Customer(SyncableEntityMixin, Base):
    """Master pelanggan servis/penjualan (mendukung akun korporat untuk Piutang Usaha)."""

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("credit_limit >= 0", name="non_negative_credit_limit"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    customer_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_corporate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    credit_limit: Mapped[Decimal] = mapped_column(
        MoneyType,
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    qris_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "suppliers.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_customers_linked_supplier",
        ),
        nullable=True,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    tickets: Mapped[list["ServiceTicket"]] = relationship("ServiceTicket", back_populates="customer", lazy="select")
    devices: Mapped[list["CustomerDevice"]] = relationship("CustomerDevice", back_populates="customer", lazy="select")
    sales_invoices: Mapped[list["SalesInvoice"]] = relationship("SalesInvoice", back_populates="customer", lazy="select")


class Supplier(SyncableEntityMixin, Base):
    """Master supplier pembelian sparepart maupun penyedia beban operasional."""

    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    supplier_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_account: Mapped[str | None] = mapped_column(String(120), nullable=True)
    qris_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    purchase_orders: Mapped[list["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="supplier", lazy="select")
    purchase_invoices: Mapped[list["PurchaseInvoice"]] = relationship("PurchaseInvoice", back_populates="supplier", lazy="select")


class MasterDeviceType(SyncableEntityMixin, Base):
    """Master jenis perangkat servis (Laptop, CPU, Printer, Proyektor, dll; SPV+ dapat menambah)."""

    __tablename__ = "master_device_types"
    __table_args__ = (
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )


class CustomerDevice(SyncableEntityMixin, Base):
    """Master unit perangkat pelanggan (stiker QR permanen DEV-...) untuk riwayat servis lintas tahun."""

    __tablename__ = "customer_devices"
    __table_args__ = (
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    device_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    brand_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_brands.id", ondelete="RESTRICT"),
        nullable=False,
    )
    device_type_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_device_types.id", ondelete="RESTRICT"),
        nullable=True,
    )
    device_model: Mapped[str] = mapped_column(String(120), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    asset_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    customer: Mapped["Customer"] = relationship("Customer", back_populates="devices")
    brand: Mapped["MasterBrand"] = relationship("MasterBrand", foreign_keys=[brand_id])
    device_type: Mapped["MasterDeviceType | None"] = relationship("MasterDeviceType", foreign_keys=[device_type_id], lazy="selectin")
    tickets: Mapped[list["ServiceTicket"]] = relationship("ServiceTicket", back_populates="device", lazy="select")
