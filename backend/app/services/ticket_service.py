"""ServiceTicketManager — Siklus penuh tiket servis, SOP Gatekeeper, Auto-PO/QR, Unreserve & RMA."""

from __future__ import annotations

import re
import urllib.parse
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rbac import SPV_UP
from app.core.security import security_manager
from app.models import (
    Customer,
    CustomerDevice,
    DownPaymentNote,
    DPStatus,
    Item,
    ItemEntityType,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    NodeOrigin,
    PartRequestStatus,
    PartUsageStatus,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    SalesInvoice,
    SalesInvoiceStatus,
    ServiceTicket,
    SparepartUnitQR,
    SparepartQRStatus,
    StockMovementType,
    SyncStatus,
    TicketPartRequest,
    TicketPartUsage,
    TicketStatus,
    TicketStatusHistory,
    TicketType,
    User,
)
from app.schemas.tickets import (
    PartRequestApproveRequest,
    PartRequestCreateRequest,
    PartReserveRequest,
    PublicTrackingHistoryItem,
    PublicTrackingPartItem,
    PublicTrackingResponse,
    TicketCancelResponse,
    TicketCreateRequest,
    TicketDiagnosisRequest,
    TicketFinishRequest,
    TicketStatusHistoryResponse,
    WarrantyRMACreateRequest,
    WhatsAppLinkResponse,
)
from app.services.audit_service import AuditService
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.services.inventory_service import InventoryService
from app.services.qr_service import QRCodeService

ZERO = Decimal("0.00")

_DURATION_RE = re.compile(r"(\d+)\s*(jam|hari|minggu|bulan)", re.IGNORECASE)


def parse_duration_to_due_at(duration_text: str | None, base_time: datetime) -> datetime | None:
    """Konversi string durasi ('3 Hari', '1 Minggu', '1 Bulan', '4 Jam') ke tenggat nyata.

    Mengikuti aturan KEP-003 (terinspirasi service-track-master): satuan hari/minggu/bulan
    ditetapkan berakhir pukul 23:59:59 pada tanggal target agar tiket baru dianggap TERLAMBAT
    setelah hari estimasi berakhir.
    """
    if not duration_text or not duration_text.strip():
        return None
    if base_time.tzinfo is None:
        base_time = base_time.replace(tzinfo=timezone.utc)
    total_hours = 0
    total_days = 0
    found = False
    for num_str, unit in _DURATION_RE.findall(duration_text):
        val = int(num_str)
        if val <= 0:
            continue
        found = True
        u = unit.lower()
        if u == "jam":
            total_hours += val
        elif u == "hari":
            total_days += val
        elif u == "minggu":
            total_days += val * 7
        elif u == "bulan":
            total_days += val * 30
    if not found:
        return None
    if total_days > 0:
        target = base_time + timedelta(days=total_days, hours=total_hours)
        return target.replace(hour=23, minute=59, second=59, microsecond=0)
    return (base_time + timedelta(hours=total_hours)).replace(microsecond=0)


class ServiceTicketManager:
    """Mengelola operasional bengkel sesuai Blueprint Final v2.0 Sec 4."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)
        self.codes = DocumentCodeGenerator()
        self.inventory = InventoryService(db)
        self.qr = QRCodeService()

    def _record_status_history(
        self,
        ticket: ServiceTicket,
        from_status: TicketStatus | None,
        to_status: TicketStatus,
        actor: User,
        notes: str | None = None,
        *,
        changed_at: datetime | None = None,
    ) -> TicketStatusHistory:
        ts = changed_at or datetime.now(timezone.utc)
        entry = TicketStatusHistory(
            ticket_id=ticket.id,
            from_status=from_status,
            to_status=to_status,
            changed_by_id=actor.id,
            notes=notes.strip() if notes and notes.strip() else None,
            changed_at=ts,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_status_history(self, ticket_id: uuid.UUID) -> list[TicketStatusHistoryResponse]:
        ticket = self._get_ticket(ticket_id)
        rows = self.db.scalars(
            select(TicketStatusHistory)
            .where(TicketStatusHistory.ticket_id == ticket.id)
            .order_by(TicketStatusHistory.changed_at.asc())
        ).all()
        return [
            TicketStatusHistoryResponse(
                id=row.id,
                ticket_id=row.ticket_id,
                from_status=row.from_status,
                to_status=row.to_status,
                to_status_label=row.to_status.portal_label,
                changed_by_name=row.changed_by.full_name if row.changed_by else "Sistem",
                notes=row.notes,
                changed_at=row.changed_at,
            )
            for row in rows
        ]

    def _get_ticket(self, ticket_id: uuid.UUID) -> ServiceTicket:
        ticket = self.db.get(ServiceTicket, ticket_id)
        if ticket is None:
            raise NotFoundError("Tiket servis tidak ditemukan.")
        return ticket

    def _assert_ticket_owner_or_spv(self, ticket: ServiceTicket, actor: User) -> None:
        if actor.role in SPV_UP:
            return
        if ticket.technician_id is None:
            raise ForbiddenError("Tiket belum diklaim. Ambil tiket dari bursa terlebih dahulu.")
        if ticket.technician_id != actor.id:
            raise ForbiddenError("Tiket ini terkunci pada akun teknisi lain.")

    def create_ticket(self, payload: TicketCreateRequest, actor: User) -> ServiceTicket:
        if self.db.get(Customer, payload.customer_id) is None:
            raise NotFoundError("Pelanggan tidak ditemukan.")
        if self.db.get(MasterBrand, payload.brand_id) is None:
            raise NotFoundError("Merk perangkat tidak ditemukan.")

        resolved_device: CustomerDevice | None = None
        device_brand_id = payload.brand_id
        device_model = payload.device_model
        device_sn = payload.serial_number
        resolved_device_type_id = payload.device_type_id
        if payload.device_id is not None:
            resolved_device = self.db.get(CustomerDevice, payload.device_id)
            if resolved_device is None:
                raise NotFoundError("Unit perangkat terdaftar tidak ditemukan.")
            device_brand_id = resolved_device.brand_id
            device_model = resolved_device.device_model
            if resolved_device_type_id is None:
                resolved_device_type_id = resolved_device.device_type_id
            if not device_sn:
                device_sn = resolved_device.serial_number
        else:
            if resolved_device_type_id is None:
                default_dt = self.db.scalar(select(MasterDeviceType).where(MasterDeviceType.name == "Laptop"))
                resolved_device_type_id = default_dt.id if default_dt else None
            dev_code = (
                payload.device_code.strip()
                if payload.device_code and payload.device_code.strip()
                else self.codes.device_code()
            )
            if self.db.scalar(select(CustomerDevice).where(CustomerDevice.device_code == dev_code)) is not None:
                raise ConflictError(f"Kode unit '{dev_code}' sudah digunakan.")
            resolved_device = CustomerDevice(
                device_code=dev_code,
                customer_id=payload.customer_id,
                brand_id=payload.brand_id,
                device_type_id=resolved_device_type_id,
                device_model=payload.device_model,
                serial_number=payload.serial_number.strip() if payload.serial_number and payload.serial_number.strip() else None,
                asset_label=payload.asset_label.strip() if payload.asset_label and payload.asset_label.strip() else None,
                is_active=True,
                node_origin=NodeOrigin(settings.NODE_ORIGIN),
                sync_status=SyncStatus.PENDING,
            )
            self.db.add(resolved_device)
            self.db.flush()

        initial_status = TicketStatus.MASUK if payload.unit_left_at_shop else TicketStatus.MENUNGGU_PART

        resolved_ticket_no = (
            payload.ticket_number.strip()
            if payload.ticket_number and payload.ticket_number.strip()
            else self.codes.ticket_number()
        )
        if self.db.scalar(select(ServiceTicket).where(ServiceTicket.ticket_number == resolved_ticket_no)) is not None:
            raise ConflictError(f"Nomor Tanda Terima '{resolved_ticket_no}' sudah digunakan.")

        est_dur = payload.estimated_duration.strip() if payload.estimated_duration else None
        now = datetime.now(timezone.utc)
        ticket = ServiceTicket(
            ticket_number=resolved_ticket_no,
            public_qr_token=security_manager.generate_secure_token(24),
            unit_qr_code=self.codes.unit_qr_code(),
            receipt_qr_code=self.codes.receipt_qr_code(),
            ticket_type=TicketType.REGULER,
            customer_id=payload.customer_id,
            received_by_id=actor.id,
            technician_id=None,  # Masuk bursa antrean terbuka
            device_id=resolved_device.id,
            device_type_id=resolved_device_type_id,
            unit_left_at_shop=payload.unit_left_at_shop,
            brand_id=device_brand_id,
            device_model=device_model,
            serial_number=device_sn,
            accessories_included=payload.accessories_included,
            initial_complaint=payload.initial_complaint,
            physical_condition_notes=payload.physical_condition_notes,
            status=initial_status,
            estimated_duration=est_dur,
            estimated_due_at=parse_duration_to_due_at(est_dur, now),
            estimated_service_fee=payload.estimated_service_fee,
            estimated_part_cost=payload.estimated_part_cost,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(ticket)
        self.db.flush()

        self._record_status_history(
            ticket,
            None,
            initial_status,
            actor,
            "Tanda terima barang dibuat" if payload.unit_left_at_shop else f"Order indent part dibuat: {payload.indent_part_name or '-'}",
            changed_at=now,
        )

        # Jika Unit Tidak Ditinggal (Indent Part), otomatis masukkan ke antrean PO sebagai CUSTOMER_CONFIRMED
        indent_name = (payload.indent_part_name or "").strip()
        if not payload.unit_left_at_shop and indent_name:
            first_cat = self.db.scalar(
                select(MasterCategory).where(MasterCategory.entity_type == ItemEntityType.BARANG_DAGANG).limit(1)
            )
            if first_cat is not None:
                self.db.add(
                    TicketPartRequest(
                        ticket_id=ticket.id,
                        requested_by_id=actor.id,
                        item_id=None,
                        category_id=first_cat.id,
                        brand_id=device_brand_id,
                        series_spec=indent_name,
                        locked_params={},
                        standardized_part_name=indent_name,
                        quantity=1,
                        estimated_sell_price=payload.estimated_part_cost,
                        status=PartRequestStatus.CUSTOMER_CONFIRMED,
                        customer_confirmed_at=datetime.now(timezone.utc),
                        node_origin=NodeOrigin(settings.NODE_ORIGIN),
                        sync_status=SyncStatus.PENDING,
                    )
                )
                self.db.flush()

        self.audit.log(
            actor=actor,
            action="TICKET_CREATED",
            entity_type="service_tickets",
            entity_id=ticket.id,
            after_data={
                "ticket_number": ticket.ticket_number,
                "status": ticket.status.value,
                "unit_left_at_shop": ticket.unit_left_at_shop,
            },
        )
        return ticket

    def mark_unit_arrived(self, ticket_id: uuid.UUID, actor: User) -> ServiceTicket:
        """Tandai unit indent sudah dibawa pelanggan ke toko -> masuk antrean teknisi."""
        ticket = self._get_ticket(ticket_id)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Order sudah lunas/dibatalkan.")
        old_status = ticket.status
        ticket.unit_left_at_shop = True
        if ticket.status == TicketStatus.MENUNGGU_PART:
            ticket.status = TicketStatus.MASUK
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, old_status, ticket.status, actor, "Unit tiba di toko, masuk antrean teknisi")
        self.audit.log(
            actor=actor,
            action="TICKET_UNIT_ARRIVED",
            entity_type="service_tickets",
            entity_id=ticket.id,
            after_data={"ticket_number": ticket.ticket_number, "status": ticket.status.value},
        )
        return ticket

    def list_open_pool(self) -> list[ServiceTicket]:
        return list(
            self.db.scalars(
                select(ServiceTicket)
                .where(ServiceTicket.status == TicketStatus.MASUK, ServiceTicket.technician_id.is_(None))
                .order_by(ServiceTicket.created_at.asc())
            ).all()
        )

    def claim_ticket(self, ticket_id: uuid.UUID, actor: User) -> ServiceTicket:
        """Self-assign bursa tiket: mengunci kepemilikan pada akun teknisi tersebut."""
        ticket = self._get_ticket(ticket_id)
        if ticket.status != TicketStatus.MASUK or ticket.technician_id is not None:
            raise ConflictError("Tiket sudah diklaim atau tidak berada di bursa antrean.")
        ticket.technician_id = actor.id
        ticket.claimed_at = datetime.now(timezone.utc)
        ticket.status = TicketStatus.DIKERJAKAN
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, TicketStatus.MASUK, TicketStatus.DIKERJAKAN, actor, "Tiket diklaim teknisi")
        self.audit.log(
            actor=actor,
            action="TICKET_CLAIMED",
            entity_type="service_tickets",
            entity_id=ticket.id,
            after_data={"technician_id": str(actor.id), "status": ticket.status.value},
        )
        return ticket

    def update_diagnosis(
        self,
        ticket_id: uuid.UUID,
        payload: TicketDiagnosisRequest,
        actor: User,
    ) -> ServiceTicket:
        ticket = self._get_ticket(ticket_id)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tiket sudah selesai/dibatalkan dan tidak dapat didiagnosa ulang.")
        self._assert_ticket_owner_or_spv(ticket, actor)

        ticket.diagnosis_damage = payload.diagnosis_damage
        ticket.diagnosis_action = payload.diagnosis_action
        ticket.diagnosis_ic_location = payload.diagnosis_ic_location
        ticket.diagnosis_notes = payload.diagnosis_notes
        ticket.diagnosed_at = datetime.now(timezone.utc)
        if payload.estimated_service_fee is not None:
            ticket.estimated_service_fee = payload.estimated_service_fee
        if payload.estimated_part_cost is not None:
            ticket.estimated_part_cost = payload.estimated_part_cost
        old_status = ticket.status
        if ticket.status in (TicketStatus.DIKERJAKAN, TicketStatus.MASUK):
            ticket.status = TicketStatus.DIAGNOSA
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        if ticket.status != old_status or payload.diagnosis_damage:
            self._record_status_history(
                ticket,
                old_status,
                ticket.status,
                actor,
                f"Diagnosa: {payload.diagnosis_damage} ({payload.diagnosis_ic_location})",
            )
        return ticket

    def request_part(
        self,
        ticket_id: uuid.UUID,
        payload: PartRequestCreateRequest,
        actor: User,
    ) -> TicketPartRequest:
        ticket = self._get_ticket(ticket_id)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tidak dapat mengajukan part pada tiket yang sudah lunas/batal.")
        self._assert_ticket_owner_or_spv(ticket, actor)

        category = self.db.get(MasterCategory, payload.category_id)
        if category is None:
            raise NotFoundError("Kategori sparepart tidak ditemukan.")
        brand: MasterBrand | None = None
        if payload.brand_id is not None:
            brand = self.db.get(MasterBrand, payload.brand_id)
            if brand is None:
                raise NotFoundError("Merk sparepart tidak ditemukan.")

        validated_params = self.inventory.validate_locked_params(category, payload.locked_params)
        std_name = Item.build_standardized_name(
            category_name=category.name,
            brand_name=brand.name if brand else None,
            series_spec=payload.series_spec,
            locked_params=validated_params,
            param_definitions=category.parameter_definitions,
        )

        req = TicketPartRequest(
            ticket_id=ticket.id,
            requested_by_id=actor.id,
            item_id=payload.item_id,
            category_id=category.id,
            brand_id=brand.id if brand else None,
            series_spec=payload.series_spec,
            locked_params=validated_params,
            standardized_part_name=std_name,
            quantity=payload.quantity,
            estimated_sell_price=payload.estimated_sell_price,
            status=PartRequestStatus.REQUESTED,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        old_status = ticket.status
        self.db.add(req)
        ticket.status = TicketStatus.MENUNGGU_PART
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, old_status, TicketStatus.MENUNGGU_PART, actor, f"Request part: {std_name}")
        return req

    def confirm_part_customer(self, request_id: uuid.UUID, actor: User) -> TicketPartRequest:
        req = self.db.get(TicketPartRequest, request_id)
        if req is None:
            raise NotFoundError("Request part tidak ditemukan.")
        if req.status != PartRequestStatus.REQUESTED:
            raise DomainError(f"Request part berstatus {req.status.value} tidak dapat dikonfirmasi pelanggan.")
        req.status = PartRequestStatus.CUSTOMER_CONFIRMED
        req.customer_confirmed_at = datetime.now(timezone.utc)
        req.sync_status = SyncStatus.PENDING
        ticket = self._get_ticket(req.ticket_id)
        ticket.customer_confirmed_at = req.customer_confirmed_at
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="PART_REQUEST_CUSTOMER_CONFIRMED",
            entity_type="ticket_part_requests",
            entity_id=req.id,
        )
        return req

    def approve_part_request_spv(
        self,
        request_id: uuid.UUID,
        payload: PartRequestApproveRequest,
        actor: User,
    ) -> tuple[TicketPartRequest, PurchaseOrder, list[str]]:
        """SPV ACC Request Part -> otomatis terbitkan Draf PO & QR Barang unik (ORDERED)."""
        req = self.db.get(TicketPartRequest, request_id)
        if req is None:
            raise NotFoundError("Request part tidak ditemukan.")
        if req.status in (PartRequestStatus.PO_CREATED, PartRequestStatus.APPROVED_SPV, PartRequestStatus.CANCELLED):
            raise ConflictError(f"Request part sudah diproses (status: {req.status.value}).")

        node = NodeOrigin(settings.NODE_ORIGIN)
        po = PurchaseOrder(
            po_number=self.codes.po_number(),
            supplier_id=payload.supplier_id,
            ticket_part_request_id=req.id,
            approved_by_id=actor.id,
            status=PurchaseOrderStatus.DRAFT,
            notes=payload.notes or f"Auto-PO dari Request Part {req.standardized_part_name}",
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(po)
        self.db.flush()

        self.db.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                item_id=req.item_id,
                description=req.standardized_part_name,
                quantity=req.quantity,
                estimated_unit_cost=payload.estimated_unit_cost,
                node_origin=node,
                sync_status=SyncStatus.PENDING,
            )
        )

        # Jika item master belum tertaut, buat item katalog agar QR unit bisa diterbitkan
        item_id = req.item_id
        if item_id is None:
            category = self.db.get(MasterCategory, req.category_id)
            brand = self.db.get(MasterBrand, req.brand_id) if req.brand_id else None
            assert category is not None
            new_item = Item(
                sku=f"AUTO-{self.codes.part_qr_code()[-10:]}",
                entity_type=ItemEntityType.BARANG_DAGANG,
                operational_subtype=None,
                category_id=category.id,
                brand_id=brand.id if brand else None,
                series_spec=req.series_spec,
                locked_params=req.locked_params,
                standardized_name=req.standardized_part_name,
                unit="pcs",
                hpp_average=payload.estimated_unit_cost,
                default_sell_price=req.estimated_sell_price,
                default_warranty_days=30,
                stock_on_hand=0,
                stock_reserved=0,
                min_stock_alert=0,
                is_active=True,
                node_origin=node,
                sync_status=SyncStatus.PENDING,
            )
            self.db.add(new_item)
            self.db.flush()
            item_id = new_item.id
            req.item_id = item_id

        qr_codes: list[str] = []
        for _ in range(req.quantity):
            code = self.codes.part_qr_code()
            self.db.add(
                SparepartUnitQR(
                    qr_code=code,
                    item_id=item_id,
                    purchase_order_id=po.id,
                    unit_hpp=payload.estimated_unit_cost,
                    status=SparepartQRStatus.ORDERED,
                    current_ticket_id=req.ticket_id,
                    node_origin=node,
                    sync_status=SyncStatus.PENDING,
                )
            )
            qr_codes.append(code)

        req.status = PartRequestStatus.PO_CREATED
        req.approved_by_id = actor.id
        req.approved_at = datetime.now(timezone.utc)
        req.purchase_order_id = po.id
        req.sync_status = SyncStatus.PENDING
        self.db.flush()

        self.audit.log(
            actor=actor,
            action="PART_REQUEST_APPROVED_AUTO_PO_QR",
            entity_type="ticket_part_requests",
            entity_id=req.id,
            after_data={
                "po_number": po.po_number,
                "generated_qr_codes": qr_codes,
            },
        )
        return req, po, qr_codes

    def reject_part_request(self, request_id: uuid.UUID, reason: str, actor: User) -> TicketPartRequest:
        req = self.db.get(TicketPartRequest, request_id)
        if req is None:
            raise NotFoundError("Request part tidak ditemukan.")
        req.status = PartRequestStatus.REJECTED
        req.rejection_reason = reason
        req.approved_by_id = actor.id
        req.approved_at = datetime.now(timezone.utc)
        req.sync_status = SyncStatus.PENDING
        self.db.flush()
        self.audit.log(
            actor=actor,
            action="PART_REQUEST_REJECTED",
            entity_type="ticket_part_requests",
            entity_id=req.id,
            reason=reason,
        )
        return req

    def reserve_part_to_ticket(
        self,
        ticket_id: uuid.UUID,
        payload: PartReserveRequest,
        actor: User,
    ) -> TicketPartUsage:
        """Scan QR part / pilih item gudang -> reserve stok ke tiket & ubah status ke PERBAIKAN."""
        ticket = self._get_ticket(ticket_id)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tidak dapat memesan part untuk tiket yang sudah lunas/batal.")
        self._assert_ticket_owner_or_spv(ticket, actor)

        unit_qr: SparepartUnitQR | None = None
        if payload.qr_code:
            unit_qr = self.db.scalar(select(SparepartUnitQR).where(SparepartUnitQR.qr_code == payload.qr_code))
            if unit_qr is None:
                raise NotFoundError(f"QR sparepart '{payload.qr_code}' tidak ditemukan.")
            if unit_qr.status not in (SparepartQRStatus.AVAILABLE, SparepartQRStatus.RETURNED_TO_STOCK):
                raise DomainError(f"QR sparepart berstatus '{unit_qr.status.value}' dan tidak tersedia untuk dipasang.")
            item = self.db.get(Item, unit_qr.item_id)
            qty = 1
        elif payload.item_id:
            item = self.db.get(Item, payload.item_id)
            qty = payload.quantity
        else:
            raise DomainError("Wajib menyertakan qr_code atau item_id untuk reservasi sparepart.")

        if item is None:
            raise NotFoundError("Item sparepart tidak ditemukan.")
        if item.stock_available < qty:
            raise DomainError(
                f"Stok available tidak cukup untuk '{item.standardized_name}' "
                f"(available={item.stock_available}, diminta={qty})."
            )

        self.inventory.record_stock_movement(
            item=item,
            movement_type=StockMovementType.RESERVE_TO_TICKET,
            qty_delta=0,
            reserved_delta=qty,
            unit_cost_hpp=unit_qr.unit_hpp if unit_qr else item.hpp_average,
            reference_type="SERVICE_TICKET",
            reference_id=ticket.id,
            created_by=actor,
            notes=f"Reserve part ke tiket {ticket.ticket_number}",
        )

        usage = TicketPartUsage(
            ticket_id=ticket.id,
            item_id=item.id,
            sparepart_unit_qr_id=unit_qr.id if unit_qr else None,
            quantity=qty,
            unit_hpp_snapshot=unit_qr.unit_hpp if unit_qr else item.hpp_average,
            unit_sell_price=payload.unit_sell_price if payload.unit_sell_price is not None else item.default_sell_price,
            warranty_days=payload.warranty_days if payload.warranty_days is not None else item.default_warranty_days,
            usage_status=PartUsageStatus.RESERVED,
            reserved_by_id=actor.id,
            reserved_at=datetime.now(timezone.utc),
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(usage)

        if unit_qr is not None:
            unit_qr.status = SparepartQRStatus.RESERVED
            unit_qr.current_ticket_id = ticket.id
            unit_qr.sync_status = SyncStatus.PENDING

        old_status = ticket.status
        if ticket.status in (TicketStatus.DIKERJAKAN, TicketStatus.DIAGNOSA, TicketStatus.MENUNGGU_PART):
            ticket.status = TicketStatus.PERBAIKAN
            ticket.sync_status = SyncStatus.PENDING
            self._record_status_history(
                ticket,
                old_status,
                TicketStatus.PERBAIKAN,
                actor,
                f"Part dipasang/reserved: {item.standardized_name}",
            )

        self.db.flush()
        return usage

    def unreserve_part(
        self,
        usage_id: uuid.UUID,
        reason: str,
        actor: User,
        *,
        _allow_cancel_cascade: bool = False,
    ) -> TicketPartUsage:
        """Batal Pasang part sebelum Faktur Jual terbit -> stok kembali available."""
        usage = self.db.get(TicketPartUsage, usage_id)
        if usage is None:
            raise NotFoundError("Data pemakaian sparepart tidak ditemukan.")
        if usage.usage_status not in (PartUsageStatus.RESERVED, PartUsageStatus.INSTALLED):
            raise DomainError(f"Part berstatus '{usage.usage_status.value}' tidak dapat di-unreserve.")

        ticket = self._get_ticket(usage.ticket_id)
        if ticket.status == TicketStatus.LUNAS:
            raise DomainError("Tiket sudah lunas; koreksi wajib melalui Void/Retur oleh SPV+.")
        if not _allow_cancel_cascade:
            self._assert_ticket_owner_or_spv(ticket, actor)

        item = self.db.get(Item, usage.item_id)
        assert item is not None
        self.inventory.record_stock_movement(
            item=item,
            movement_type=StockMovementType.UNRESERVE_TO_STOCK,
            qty_delta=0,
            reserved_delta=-usage.quantity,
            unit_cost_hpp=usage.unit_hpp_snapshot,
            reference_type="SERVICE_TICKET_UNRESERVE",
            reference_id=ticket.id,
            created_by=actor,
            notes=f"Unreserve {ticket.ticket_number}: {reason}",
        )

        usage.usage_status = PartUsageStatus.UNRESERVED
        usage.unreserved_by_id = actor.id
        usage.unreserved_at = datetime.now(timezone.utc)
        usage.unreserve_reason = reason
        usage.sync_status = SyncStatus.PENDING

        if usage.sparepart_unit_qr_id is not None:
            unit_qr = self.db.get(SparepartUnitQR, usage.sparepart_unit_qr_id)
            if unit_qr is not None:
                unit_qr.status = SparepartQRStatus.AVAILABLE
                unit_qr.current_ticket_id = None
                unit_qr.sync_status = SyncStatus.PENDING

        self.db.flush()
        self.audit.log(
            actor=actor,
            action="PART_UNRESERVED",
            entity_type="ticket_part_usages",
            entity_id=usage.id,
            reason=reason,
            after_data={"ticket_number": ticket.ticket_number, "qty": usage.quantity},
        )
        return usage

    def start_running_test(self, ticket_id: uuid.UUID, actor: User) -> ServiceTicket:
        """SOP Gatekeeper (< 1 ms): tolak jika parameter diagnosa motherboard kosong."""
        ticket = self._get_ticket(ticket_id)
        self._assert_ticket_owner_or_spv(ticket, actor)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tiket sudah lunas/batal.")

        missing = [
            label
            for label, val in [
                ("Kerusakan", ticket.diagnosis_damage),
                ("Tindakan", ticket.diagnosis_action),
                ("Kode Lokasi IC", ticket.diagnosis_ic_location),
            ]
            if not val or not val.strip()
        ]
        if missing:
            raise DomainError(
                f"SOP Gatekeeper: tidak dapat masuk RUNNING_TEST karena parameter diagnosa kosong: {', '.join(missing)}."
            )

        old_status = ticket.status
        ticket.status = TicketStatus.RUNNING_TEST
        ticket.running_test_started_at = datetime.now(timezone.utc)
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, old_status, TicketStatus.RUNNING_TEST, actor, "Mulai Running Test (QC)")
        return ticket

    def finish_ticket(
        self,
        ticket_id: uuid.UUID,
        payload: TicketFinishRequest,
        actor: User,
    ) -> ServiceTicket:
        """Lolos Running Test -> SELESAI, atau Interupsi Selesai (wajib alasan di Audit Log)."""
        ticket = self._get_ticket(ticket_id)
        self._assert_ticket_owner_or_spv(ticket, actor)
        if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL):
            raise DomainError("Tiket sudah lunas/batal.")

        now = datetime.now(timezone.utc)
        if payload.is_interrupted:
            if not payload.interruption_reason:
                raise DomainError("Interupsi Selesai (Customer Urgent) wajib menyertakan alasan.")
            old_status = ticket.status
            ticket.is_interrupted_finish = True
            ticket.interruption_reason = payload.interruption_reason
            ticket.interrupted_by_id = actor.id
            ticket.status = TicketStatus.SELESAI
            ticket.completed_at = now
            ticket.sync_status = SyncStatus.PENDING
            self.db.flush()
            self._record_status_history(
                ticket,
                old_status,
                TicketStatus.SELESAI,
                actor,
                f"Interupsi Selesai: {payload.interruption_reason}",
                changed_at=now,
            )
            self.audit.log(
                actor=actor,
                action="INTERUPSI_SELESAI",
                entity_type="service_tickets",
                entity_id=ticket.id,
                reason=payload.interruption_reason,
                after_data={"ticket_number": ticket.ticket_number},
            )
            return ticket

        if ticket.status != TicketStatus.RUNNING_TEST:
            raise DomainError("Penyelesaian normal hanya diizinkan dari status RUNNING_TEST. Gunakan Interupsi Selesai jika darurat.")

        started = ticket.running_test_started_at
        if started is not None:
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            ticket.running_test_duration_minutes = max(0, int((now - started).total_seconds() // 60))
        old_status = ticket.status
        ticket.running_test_completed_at = now
        ticket.status = TicketStatus.SELESAI
        ticket.completed_at = now
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, old_status, TicketStatus.SELESAI, actor, "Lolos Running Test & siap diambil", changed_at=now)
        return ticket

    def cancel_ticket(self, ticket_id: uuid.UUID, reason: str, actor: User) -> TicketCancelResponse:
        """Batal servis -> otomatis unreserve seluruh part terpasang & laporkan DP aktif."""
        ticket = self._get_ticket(ticket_id)
        if ticket.status == TicketStatus.LUNAS:
            raise DomainError("Tiket sudah lunas; gunakan mekanisme Void/Retur oleh SPV+.")
        if ticket.status == TicketStatus.BATAL:
            raise ConflictError("Tiket sudah dibatalkan sebelumnya.")

        active_usages = list(
            self.db.scalars(
                select(TicketPartUsage).where(
                    TicketPartUsage.ticket_id == ticket.id,
                    TicketPartUsage.usage_status.in_([PartUsageStatus.RESERVED, PartUsageStatus.INSTALLED]),
                )
            ).all()
        )
        for usage in active_usages:
            self.unreserve_part(
                usage.id,
                f"Pembatalan tiket: {reason}",
                actor,
                _allow_cancel_cascade=True,
            )

        old_status = ticket.status
        ticket.status = TicketStatus.BATAL
        ticket.cancelled_at = datetime.now(timezone.utc)
        ticket.cancellation_reason = reason
        ticket.sync_status = SyncStatus.PENDING
        self.db.flush()
        self._record_status_history(ticket, old_status, TicketStatus.BATAL, actor, f"Dibatalkan: {reason}")

        active_dps = list(
            self.db.scalars(
                select(DownPaymentNote).where(
                    DownPaymentNote.ticket_id == ticket.id,
                    DownPaymentNote.status == DPStatus.ACTIVE,
                )
            ).all()
        )
        dp_total = sum((Decimal(str(dp.amount)) for dp in active_dps), ZERO)

        self.audit.log(
            actor=actor,
            action="TICKET_CANCELLED",
            entity_type="service_tickets",
            entity_id=ticket.id,
            reason=reason,
            after_data={"unreserved_parts": len(active_usages), "active_dp_total": str(dp_total)},
        )
        return TicketCancelResponse(
            ticket=ticket,
            unreserved_part_count=len(active_usages),
            active_dp_ids=[dp.id for dp in active_dps],
            active_dp_total=dp_total,
        )

    def create_warranty_rma(self, payload: WarrantyRMACreateRequest, actor: User) -> ServiceTicket:
        """Klaim Garansi (RMA): referensi Faktur Jual asal; biaya jasa Rp 0 jika masih bergaransi."""
        parent_inv = self.db.get(SalesInvoice, payload.parent_sales_invoice_id)
        if parent_inv is None:
            raise NotFoundError("Faktur Jual asal tidak ditemukan.")
        if parent_inv.status == SalesInvoiceStatus.VOIDED:
            raise DomainError("Tidak dapat membuat klaim RMA dari Faktur Jual yang telah di-void.")

        today = date.today()
        in_warranty = any(
            item.warranty_expires_at is not None and item.warranty_expires_at >= today
            for item in parent_inv.items
        )

        # Ambil merk & model dari tiket asal jika ada
        brand_id: uuid.UUID | None = None
        device_id: uuid.UUID | None = None
        device_model = "Perangkat RMA"
        serial_number: str | None = None
        if parent_inv.ticket_id:
            orig_ticket = self.db.get(ServiceTicket, parent_inv.ticket_id)
            if orig_ticket:
                brand_id = orig_ticket.brand_id
                device_id = orig_ticket.device_id
                device_model = orig_ticket.device_model
                serial_number = orig_ticket.serial_number
        if brand_id is None:
            fallback_brand = self.db.scalar(select(MasterBrand).limit(1))
            if fallback_brand is None:
                raise DomainError("Master merk belum tersedia untuk membuat tiket RMA.")
            brand_id = fallback_brand.id

        rma_ticket = ServiceTicket(
            ticket_number=self.codes.ticket_number(),
            public_qr_token=security_manager.generate_secure_token(24),
            unit_qr_code=self.codes.unit_qr_code(),
            receipt_qr_code=self.codes.receipt_qr_code(),
            ticket_type=TicketType.GARANSI_RMA,
            parent_sales_invoice_id=parent_inv.id,
            is_under_warranty=in_warranty,
            customer_id=parent_inv.customer_id,
            received_by_id=actor.id,
            technician_id=None,
            device_id=device_id,
            brand_id=brand_id,
            device_model=device_model,
            serial_number=serial_number,
            initial_complaint=payload.complaint,
            physical_condition_notes=payload.physical_condition_notes,
            status=TicketStatus.MASUK,
            estimated_service_fee=ZERO if in_warranty else Decimal("0.00"),
            estimated_part_cost=ZERO,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(rma_ticket)
        self.db.flush()
        self._record_status_history(
            rma_ticket,
            None,
            TicketStatus.MASUK,
            actor,
            f"Klaim Garansi (RMA) dari {parent_inv.invoice_number}",
        )
        self.audit.log(
            actor=actor,
            action="TICKET_RMA_CREATED",
            entity_type="service_tickets",
            entity_id=rma_ticket.id,
            after_data={
                "parent_invoice": parent_inv.invoice_number,
                "is_under_warranty": in_warranty,
            },
        )
        return rma_ticket

    def get_public_tracking(self, public_qr_token: str) -> PublicTrackingResponse:
        """Portal publik tanpa login: sembunyikan nama teknisi, HPP, & samarkan nomor HP."""
        ticket = self.db.scalar(
            select(ServiceTicket).where(ServiceTicket.public_qr_token == public_qr_token)
        )
        if ticket is None:
            raise NotFoundError("Tiket pelacakan tidak ditemukan.")
        customer = self.db.get(Customer, ticket.customer_id)
        brand = self.db.get(MasterBrand, ticket.brand_id)
        est_service = Decimal(str(ticket.estimated_service_fee))
        est_part = Decimal(str(ticket.estimated_part_cost))
        estimated_total = est_service + est_part

        dp_rows = self.db.scalars(
            select(DownPaymentNote).where(
                DownPaymentNote.ticket_id == ticket.id,
                DownPaymentNote.status.in_([DPStatus.ACTIVE, DPStatus.APPLIED]),
            )
        ).all()
        dp_paid_total = sum((Decimal(str(dp.amount)) for dp in dp_rows), ZERO)

        usage_rows = self.db.execute(
            select(TicketPartUsage, Item.standardized_name)
            .join(Item, TicketPartUsage.item_id == Item.id)
            .where(
                TicketPartUsage.ticket_id == ticket.id,
                TicketPartUsage.usage_status.in_(
                    [
                        PartUsageStatus.RESERVED,
                        PartUsageStatus.INSTALLED,
                        PartUsageStatus.INVOICED,
                    ]
                ),
            )
            .order_by(TicketPartUsage.created_at.asc())
        ).all()
        approved_parts = [
            PublicTrackingPartItem(
                name=item_name,
                quantity=usage.quantity,
                sell_price=Decimal(str(usage.unit_sell_price)),
            )
            for usage, item_name in usage_rows
        ]

        history_rows = self.db.scalars(
            select(TicketStatusHistory)
            .where(TicketStatusHistory.ticket_id == ticket.id)
            .order_by(TicketStatusHistory.changed_at.asc())
        ).all()
        status_history = [
            PublicTrackingHistoryItem(
                status_code=row.to_status,
                status_label=row.to_status.portal_label,
                notes=row.notes,
                changed_at=row.changed_at,
            )
            for row in history_rows
        ]

        return PublicTrackingResponse(
            ticket_number=ticket.ticket_number,
            ticket_type=ticket.ticket_type,
            device_brand=brand.name if brand else "-",
            device_model=ticket.device_model,
            masked_phone=self.qr.mask_phone(customer.phone if customer else ""),
            status_code=ticket.status,
            status_label=ticket.status.portal_label,
            initial_complaint=ticket.initial_complaint,
            accessories_included=ticket.accessories_included,
            estimated_duration=ticket.estimated_duration,
            estimated_due_at=ticket.estimated_due_at,
            estimated_service_fee=est_service,
            estimated_part_cost=est_part,
            estimated_total=estimated_total if estimated_total > ZERO else None,
            dp_paid_total=dp_paid_total,
            approved_parts=approved_parts,
            status_history=status_history,
            is_under_warranty=ticket.is_under_warranty,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
        )

    def build_whatsapp_link(self, ticket_id: uuid.UUID) -> WhatsAppLinkResponse:
        """Bantu fitur 1-Klik WA untuk Kasir mengabarkan status servis & link tracking."""
        ticket = self._get_ticket(ticket_id)
        customer = self.db.get(Customer, ticket.customer_id)
        assert customer is not None
        phone = customer.phone.strip().replace("+", "").replace("-", "").replace(" ", "")
        if phone.startswith("0"):
            phone = "62" + phone[1:]
        track_url = self.qr.build_public_tracking_url(ticket.public_qr_token)
        message = (
            f"Halo {customer.full_name}, pembaruan tiket servis SynchTech #{ticket.ticket_number} "
            f"({ticket.device_model}): status *{ticket.status.portal_label}*. "
            f"Pantau progres di: {track_url}"
        )
        wa_url = f"https://wa.me/{phone}?text={urllib.parse.quote(message)}"
        return WhatsAppLinkResponse(
            ticket_number=ticket.ticket_number,
            customer_phone=customer.phone,
            whatsapp_url=wa_url,
            message=message,
        )
