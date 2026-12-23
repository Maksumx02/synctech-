"""InventoryService — Master Terkunci, Penamaan Otomatis, Stock Ledger Append-Only & Opname."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    CategoryParameterDefinition,
    Item,
    ItemEntityType,
    MasterBrand,
    MasterCategory,
    NodeOrigin,
    StockMovement,
    StockMovementType,
    StockOpname,
    StockOpnameLine,
    StockOpnameStatus,
    SyncStatus,
    User,
)
from app.schemas.master_data import BrandCreate, CategoryCreate, ItemCreate, ItemUpdate
from app.schemas.transactions import StockOpnameCreateRequest
from app.services.accounting_service import AccountingLedgerService
from app.services.audit_service import AuditService
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import ConflictError, DomainError, NotFoundError

ZERO = Decimal("0.00")


class InventoryService:
    """Mengelola taksonomi terkunci, item 3 entitas, alokasi ongkir, dan mutasi stok."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)
        self.codes = DocumentCodeGenerator()

    def create_brand(self, payload: BrandCreate, actor: User) -> MasterBrand:
        dup = self.db.scalar(
            select(MasterBrand).where(func.lower(func.trim(MasterBrand.name)) == payload.name.lower())
        )
        if dup is not None:
            raise ConflictError(f"Merk '{payload.name}' sudah terdaftar (terdeteksi duplikat case-insensitive: '{dup.name}').")
        brand = MasterBrand(
            name=payload.name,
            is_active=True,
            created_by_id=actor.id,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(brand)
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="BRAND_CREATED",
            entity_type="master_brands",
            entity_id=brand.id,
            after_data={"name": brand.name},
        )
        return brand

    def create_category(self, payload: CategoryCreate, actor: User) -> MasterCategory:
        if payload.entity_type == ItemEntityType.BARANG_OPERASIONAL and payload.operational_subtype is None:
            raise DomainError("Kategori BARANG_OPERASIONAL wajib memiliki operational_subtype (RUTIN_BULANAN / CONSUMABLE).")
        if payload.entity_type != ItemEntityType.BARANG_OPERASIONAL and payload.operational_subtype is not None:
            raise DomainError("operational_subtype hanya boleh diisi untuk kategori BARANG_OPERASIONAL.")

        dup = self.db.scalar(
            select(MasterCategory).where(func.lower(func.trim(MasterCategory.name)) == payload.name.lower())
        )
        if dup is not None:
            raise ConflictError(f"Kategori '{payload.name}' sudah terdaftar (duplikat: '{dup.name}').")

        node = NodeOrigin(settings.NODE_ORIGIN)
        category = MasterCategory(
            name=payload.name,
            entity_type=payload.entity_type,
            operational_subtype=payload.operational_subtype,
            is_sparepart=payload.is_sparepart,
            is_active=True,
            created_by_id=actor.id,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(category)
        self.db.flush()

        for pdef in payload.parameter_definitions:
            self.db.add(
                CategoryParameterDefinition(
                    category_id=category.id,
                    param_order=pdef.param_order,
                    param_name=pdef.param_name,
                    allowed_values=pdef.allowed_values,
                    is_required=pdef.is_required,
                    format_template=pdef.format_template,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )
        self.db.flush()
        self.db.refresh(category)
        self.audit.log(
            actor=actor,
            action="CATEGORY_CREATED",
            entity_type="master_categories",
            entity_id=category.id,
            after_data={"name": category.name, "entity_type": category.entity_type.value},
        )
        return category

    def validate_locked_params(
        self,
        category: MasterCategory,
        locked_params: dict[str, str],
    ) -> dict[str, str]:
        """Validasi deterministik parameter terkunci khusus kategori sparepart (< 1 ms)."""
        param_defs = self.db.scalars(
            select(CategoryParameterDefinition)
            .where(CategoryParameterDefinition.category_id == category.id)
            .order_by(CategoryParameterDefinition.param_order)
        ).all()
        if not param_defs:
            return dict(locked_params or {})

        normalized: dict[str, str] = {}
        for pdef in param_defs:
            val = (locked_params or {}).get(pdef.param_name)
            if val is None or not str(val).strip():
                if pdef.is_required:
                    raise DomainError(
                        f"Parameter wajib '{pdef.param_name}' untuk kategori '{category.name}' harus dipilih."
                    )
                continue
            cleaned = str(val).strip()
            if cleaned not in pdef.allowed_values:
                raise DomainError(
                    f"Nilai '{cleaned}' tidak valid untuk parameter '{pdef.param_name}'. "
                    f"Pilihan resmi: {pdef.allowed_values}"
                )
            normalized[pdef.param_name] = cleaned
        return normalized

    def create_item(self, payload: ItemCreate, actor: User) -> Item:
        category = self.db.get(MasterCategory, payload.category_id)
        if category is None:
            raise NotFoundError("Kategori barang tidak ditemukan.")

        resolved_sku = payload.sku or self.codes.item_sku(
            "JSA" if category.entity_type == ItemEntityType.BARANG_SERVIS else "BRG"
        )
        if self.db.scalar(select(Item).where(Item.sku == resolved_sku)) is not None:
            raise ConflictError(f"SKU '{resolved_sku}' sudah digunakan.")

        brand: MasterBrand | None = None
        if payload.brand_id is not None:
            brand = self.db.get(MasterBrand, payload.brand_id)
            if brand is None:
                raise NotFoundError("Merk barang tidak ditemukan.")

        validated_params = self.validate_locked_params(category, payload.locked_params)
        std_name = Item.build_standardized_name(
            category_name=category.name,
            brand_name=brand.name if brand else None,
            series_spec=payload.series_spec,
            locked_params=validated_params,
            param_definitions=category.parameter_definitions,
        )
        item = Item(
            sku=resolved_sku,
            entity_type=category.entity_type,
            operational_subtype=category.operational_subtype,
            category_id=category.id,
            brand_id=brand.id if brand else None,
            series_spec=payload.series_spec,
            locked_params=validated_params,
            standardized_name=std_name,
            unit=payload.unit,
            hpp_average=ZERO,
            default_sell_price=payload.default_sell_price,
            default_warranty_days=payload.default_warranty_days if category.entity_type == ItemEntityType.BARANG_DAGANG else 0,
            stock_on_hand=0,
            stock_reserved=0,
            min_stock_alert=payload.min_stock_alert,
            default_expense_account_id=payload.default_expense_account_id,
            is_active=True,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(item)
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="ITEM_CREATED",
            entity_type="items",
            entity_id=item.id,
            after_data={"sku": item.sku, "standardized_name": item.standardized_name},
        )
        return item

    def update_item(self, item_id: uuid.UUID, payload: ItemUpdate, actor: User) -> Item:
        item = self.db.get(Item, item_id)
        if item is None:
            raise NotFoundError("Item tidak ditemukan.")
        if payload.series_spec is not None:
            item.series_spec = payload.series_spec.strip()
            category = self.db.get(MasterCategory, item.category_id)
            brand = self.db.get(MasterBrand, item.brand_id) if item.brand_id else None
            if category:
                item.standardized_name = Item.build_standardized_name(
                    category_name=category.name,
                    brand_name=brand.name if brand else None,
                    series_spec=item.series_spec,
                    locked_params=item.locked_params,
                    param_definitions=category.parameter_definitions,
                )
        if payload.default_sell_price is not None:
            item.default_sell_price = payload.default_sell_price
        if payload.default_warranty_days is not None:
            item.default_warranty_days = payload.default_warranty_days
        if payload.min_stock_alert is not None:
            item.min_stock_alert = payload.min_stock_alert
        if payload.is_active is not None:
            item.is_active = payload.is_active
        item.sync_status = SyncStatus.PENDING
        self.db.flush()
        return item

    def record_stock_movement(
        self,
        *,
        item: Item,
        movement_type: StockMovementType,
        qty_delta: int,
        reserved_delta: int,
        unit_cost_hpp: Decimal,
        reference_type: str,
        reference_id: uuid.UUID | None,
        created_by: User,
        notes: str | None = None,
    ) -> StockMovement:
        """Append mutasi stok secara atomik (mematuhi trigger PG maupun fallback SQLite)."""
        if item.entity_type != ItemEntityType.BARANG_DAGANG:
            raise DomainError(f"Mutasi stok hanya berlaku untuk BARANG_DAGANG (item '{item.standardized_name}').")
        if qty_delta == 0 and reserved_delta == 0:
            raise DomainError("Mutasi stok tidak boleh bernilai nol.")

        new_on_hand = item.stock_on_hand + qty_delta
        new_reserved = item.stock_reserved + reserved_delta
        if new_on_hand < 0:
            raise DomainError(
                f"Stok fisik tidak mencukupi untuk '{item.standardized_name}' "
                f"(tersisa {item.stock_on_hand}, perubahan {qty_delta})."
            )
        if new_reserved < 0 or new_reserved > new_on_hand:
            raise DomainError(
                f"Stok reserved tidak valid untuk '{item.standardized_name}' "
                f"(on_hand={new_on_hand}, reserved={new_reserved})."
            )

        movement = StockMovement(
            item_id=item.id,
            movement_type=movement_type,
            qty_delta=qty_delta,
            reserved_delta=reserved_delta,
            unit_cost_hpp=unit_cost_hpp,
            reference_type=reference_type,
            reference_id=reference_id,
            notes=notes,
            created_by_id=created_by.id,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(movement)
        self.db.flush()

        # Di PostgreSQL, trigger AFTER INSERT memperbarui items otomatis.
        # Di dialek non-PostgreSQL (SQLite uji lokal), sinkronkan dari Python.
        bind = self.db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            self.db.refresh(item)
        else:
            item.stock_on_hand = new_on_hand
            item.stock_reserved = new_reserved
            item.sync_status = SyncStatus.PENDING
            self.db.flush()

        return movement

    @staticmethod
    def allocate_shipping_proportionally(
        line_subtotals: list[Decimal],
        quantities: list[int],
        shipping_cost: Decimal,
    ) -> list[Decimal]:
        """Alokasi ongkir proporsional per nilai barang (sisa pembulatan di baris terakhir)."""
        n = len(line_subtotals)
        if n == 0:
            return []
        if shipping_cost <= ZERO:
            return [ZERO for _ in range(n)]

        total_subtotal = sum(line_subtotals, ZERO)
        total_qty = sum(quantities)
        allocated: list[Decimal] = []
        running = ZERO

        for idx in range(n):
            if idx == n - 1:
                allocated.append((shipping_cost - running).quantize(Decimal("0.01")))
            else:
                if total_subtotal > ZERO:
                    share = (shipping_cost * line_subtotals[idx] / total_subtotal).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                else:
                    share = (shipping_cost * Decimal(quantities[idx]) / Decimal(total_qty)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                allocated.append(share)
                running += share
        return allocated

    def create_opname(self, payload: StockOpnameCreateRequest, actor: User) -> StockOpname:
        node = NodeOrigin(settings.NODE_ORIGIN)
        opname = StockOpname(
            opname_number=self.codes.opname_number(),
            status=StockOpnameStatus.DRAFT,
            notes=payload.notes,
            created_by_id=actor.id,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(opname)
        self.db.flush()

        seen_items: set[uuid.UUID] = set()
        for line_in in payload.lines:
            if line_in.item_id in seen_items:
                raise DomainError("Item duplikat dalam satu sesi stok opname tidak diperbolehkan.")
            seen_items.add(line_in.item_id)
            item = self.db.get(Item, line_in.item_id)
            if item is None:
                raise NotFoundError(f"Item {line_in.item_id} tidak ditemukan.")
            if item.entity_type != ItemEntityType.BARANG_DAGANG:
                raise DomainError("Stok opname hanya berlaku untuk BARANG_DAGANG.")
            self.db.add(
                StockOpnameLine(
                    opname_id=opname.id,
                    item_id=item.id,
                    system_qty=item.stock_on_hand,
                    physical_qty=line_in.physical_qty,
                    variance_qty=line_in.physical_qty - item.stock_on_hand,
                    unit_hpp_snapshot=item.hpp_average,
                    notes=line_in.notes,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )
        self.db.flush()
        self.db.refresh(opname)
        return opname

    def approve_opname(self, opname_id: uuid.UUID, actor: User) -> StockOpname:
        opname = self.db.get(StockOpname, opname_id)
        if opname is None:
            raise NotFoundError("Sesi stok opname tidak ditemukan.")
        if opname.status == StockOpnameStatus.APPROVED:
            raise ConflictError("Sesi stok opname sudah disetujui sebelumnya.")

        net_value = ZERO
        for line in opname.lines:
            if line.variance_qty == 0:
                continue
            item = self.db.get(Item, line.item_id)
            if item is None:
                continue
            self.record_stock_movement(
                item=item,
                movement_type=StockMovementType.OPNAME_ADJUSTMENT,
                qty_delta=line.variance_qty,
                reserved_delta=0,
                unit_cost_hpp=line.unit_hpp_snapshot,
                reference_type="STOCK_OPNAME",
                reference_id=opname.id,
                created_by=actor,
                notes=f"Penyesuaian opname {opname.opname_number}",
            )
            net_value += Decimal(line.variance_qty) * Decimal(str(line.unit_hpp_snapshot))

        ledger = AccountingLedgerService(self.db)
        journal = ledger.post_stock_opname_adjustment(
            opname_id=opname.id,
            opname_number=opname.opname_number,
            net_adjustment_value=net_value.quantize(Decimal("0.01")),
            actor=actor,
        )
        opname.status = StockOpnameStatus.APPROVED
        opname.approved_by_id = actor.id
        opname.approved_at = datetime.now(timezone.utc)
        opname.journal_entry_id = journal.id if journal else None
        opname.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="STOCK_OPNAME_APPROVED",
            entity_type="stock_opnames",
            entity_id=opname.id,
            after_data={"opname_number": opname.opname_number, "net_adjustment_value": str(net_value)},
        )
        return opname
