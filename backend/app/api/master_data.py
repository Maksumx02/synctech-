"""Router Master Data terkunci (Merk/Kategori SPV+, Item bebas HPP untuk Teknisi, Pelanggan & Supplier)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_db
from app.core.rbac import KASIR_UP, RBACPolicy, SPV_UP
from app.models import (
    Customer,
    CustomerDevice,
    Item,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    NodeOrigin,
    ServiceTicket,
    Supplier,
    SyncStatus,
    User,
)
from app.schemas.master_data import (
    BrandCreate,
    BrandResponse,
    CategoryCreate,
    CategoryResponse,
    ContactCreate,
    ContactResponse,
    ContactUpdate,
    CustomerCreate,
    CustomerDeviceCreate,
    CustomerDeviceHistoryResponse,
    CustomerDeviceResponse,
    CustomerResponse,
    CustomerUpdate,
    DeviceHistoryTicketItem,
    DeviceTypeCreate,
    DeviceTypeResponse,
    ItemCreate,
    ItemResponse,
    ItemTechnicianResponse,
    ItemUpdate,
    SupplierCreate,
    SupplierResponse,
)
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import ConflictError, DomainError, NotFoundError
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/api/master", tags=["Master Data"])


@router.get("/brands", response_model=list[BrandResponse])
def list_brands(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[BrandResponse]:
    rows = db.scalars(select(MasterBrand).order_by(MasterBrand.name.asc())).all()
    return [BrandResponse.model_validate(b) for b in rows]


@router.post("/brands", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
def create_brand(
    payload: BrandCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> BrandResponse:
    brand = InventoryService(db).create_brand(payload, actor)
    db.commit()
    db.refresh(brand)
    return BrandResponse.model_validate(brand)


@router.get("/device-types", response_model=list[DeviceTypeResponse])
def list_device_types(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DeviceTypeResponse]:
    rows = db.scalars(select(MasterDeviceType).order_by(MasterDeviceType.name.asc())).all()
    return [DeviceTypeResponse.model_validate(dt) for dt in rows]


@router.post("/device-types", response_model=DeviceTypeResponse, status_code=status.HTTP_201_CREATED)
def create_device_type(
    payload: DeviceTypeCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> DeviceTypeResponse:
    existing = db.scalar(
        select(MasterDeviceType).where(func.lower(MasterDeviceType.name) == payload.name.strip().lower())
    )
    if existing is not None:
        raise ConflictError(f"Jenis perangkat '{payload.name}' sudah terdaftar.")
    dt = MasterDeviceType(
        name=payload.name.strip(),
        is_active=True,
        created_by_id=actor.id,
        node_origin=NodeOrigin(settings.NODE_ORIGIN),
        sync_status=SyncStatus.PENDING,
    )
    db.add(dt)
    db.commit()
    db.refresh(dt)
    return DeviceTypeResponse.model_validate(dt)


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CategoryResponse]:
    rows = db.scalars(select(MasterCategory).order_by(MasterCategory.name.asc())).all()
    return [CategoryResponse.model_validate(c) for c in rows]


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> CategoryResponse:
    cat = InventoryService(db).create_category(payload, actor)
    db.commit()
    db.refresh(cat)
    return CategoryResponse.model_validate(cat)


@router.get("/items")
def list_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    """Isolasi RBAC: sembunyikan HPP (hpp_average) secara penuh jika pemanggil adalah Teknisi."""
    rows = db.scalars(select(Item).order_by(Item.standardized_name.asc())).all()
    if RBACPolicy.can_view_hpp(current_user.role):
        return [ItemResponse.model_validate(i).model_dump(mode="json") for i in rows]
    return [ItemTechnicianResponse.model_validate(i).model_dump(mode="json") for i in rows]


@router.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> ItemResponse:
    item = InventoryService(db).create_item(payload, actor)
    db.commit()
    db.refresh(item)
    return ItemResponse.model_validate(item)


@router.patch("/items/{item_id}", response_model=ItemResponse)
def update_item(
    item_id: uuid.UUID,
    payload: ItemUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> ItemResponse:
    item = InventoryService(db).update_item(item_id, payload, actor)
    db.commit()
    db.refresh(item)
    return ItemResponse.model_validate(item)


@router.get("/customers", response_model=list[CustomerResponse])
def list_customers(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[CustomerResponse]:
    rows = db.scalars(select(Customer).order_by(Customer.full_name.asc())).all()
    return [CustomerResponse.model_validate(c) for c in rows]


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> CustomerResponse:
    cust = Customer(
        customer_code=DocumentCodeGenerator().customer_code(),
        full_name=payload.full_name,
        phone=payload.phone,
        address=payload.address,
        is_corporate=payload.is_corporate,
        credit_limit=payload.credit_limit,
        qris_payload=payload.qris_payload.strip() if payload.qris_payload and payload.qris_payload.strip() else None,
        notes=payload.notes,
        is_active=True,
        node_origin=NodeOrigin(settings.NODE_ORIGIN),
        sync_status=SyncStatus.PENDING,
    )
    db.add(cust)
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)


@router.patch("/customers/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> CustomerResponse:
    cust = db.get(Customer, customer_id)
    if cust is None:
        raise NotFoundError("Pelanggan tidak ditemukan.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cust, field, value)
    cust.sync_status = SyncStatus.PENDING
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)


@router.get("/suppliers", response_model=list[SupplierResponse])
def list_suppliers(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[SupplierResponse]:
    rows = db.scalars(select(Supplier).order_by(Supplier.name.asc())).all()
    return [SupplierResponse.model_validate(s) for s in rows]


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> SupplierResponse:
    sup = Supplier(
        supplier_code=DocumentCodeGenerator().supplier_code(),
        name=payload.name,
        phone=payload.phone,
        address=payload.address,
        bank_account=payload.bank_account,
        qris_payload=payload.qris_payload.strip() if payload.qris_payload and payload.qris_payload.strip() else None,
        notes=payload.notes,
        is_active=True,
        node_origin=NodeOrigin(settings.NODE_ORIGIN),
        sync_status=SyncStatus.PENDING,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return SupplierResponse.model_validate(sup)


def _contact_from_pair(cust: Customer | None, sup: Supplier | None) -> ContactResponse:
    if cust is not None:
        return ContactResponse(
            contact_key=f"cust:{cust.id}",
            customer_id=cust.id,
            supplier_id=sup.id if sup else None,
            customer_code=cust.customer_code,
            supplier_code=sup.supplier_code if sup else None,
            full_name=cust.full_name,
            phone=cust.phone,
            address=cust.address or (sup.address if sup else None),
            bank_account=sup.bank_account if sup else None,
            qris_payload=cust.qris_payload or (sup.qris_payload if sup else None),
            is_customer=True,
            is_supplier=sup is not None,
            is_corporate=cust.is_corporate,
            credit_limit=cust.credit_limit,
            notes=cust.notes or (sup.notes if sup else None),
            is_active=cust.is_active,
        )
    assert sup is not None
    return ContactResponse(
        contact_key=f"sup:{sup.id}",
        customer_id=None,
        supplier_id=sup.id,
        customer_code=None,
        supplier_code=sup.supplier_code,
        full_name=sup.name,
        phone=sup.phone or "-",
        address=sup.address,
        bank_account=sup.bank_account,
        qris_payload=sup.qris_payload,
        is_customer=False,
        is_supplier=True,
        is_corporate=False,
        notes=sup.notes,
        is_active=sup.is_active,
    )


@router.get("/contacts", response_model=list[ContactResponse])
def list_contacts(
    role: str | None = Query(default=None, pattern="^(customer|supplier)$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[ContactResponse]:
    """Daftar kontak terpadu: Pelanggan, Pemasok, atau keduanya dalam satu entitas."""
    customers = db.scalars(select(Customer).order_by(Customer.full_name.asc())).all()
    suppliers = db.scalars(select(Supplier).order_by(Supplier.name.asc())).all()
    sup_by_id = {s.id: s for s in suppliers}
    linked_sup_ids: set[uuid.UUID] = set()
    rows: list[ContactResponse] = []

    for cust in customers:
        linked = sup_by_id.get(cust.linked_supplier_id) if cust.linked_supplier_id else None
        if linked is not None:
            linked_sup_ids.add(linked.id)
        rows.append(_contact_from_pair(cust, linked))

    for sup in suppliers:
        if sup.id not in linked_sup_ids:
            rows.append(_contact_from_pair(None, sup))

    if role == "customer":
        rows = [r for r in rows if r.is_customer]
    elif role == "supplier":
        rows = [r for r in rows if r.is_supplier]
    rows.sort(key=lambda r: r.full_name.lower())
    return rows


@router.post("/contacts", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: ContactCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> ContactResponse:
    if not payload.is_customer and not payload.is_supplier:
        raise DomainError("Minimal satu peran wajib dipilih: Pelanggan dan/atau Pemasok.")
    codes = DocumentCodeGenerator()
    node = NodeOrigin(settings.NODE_ORIGIN)
    cleaned_qris = payload.qris_payload.strip() if payload.qris_payload and payload.qris_payload.strip() else None

    sup: Supplier | None = None
    if payload.is_supplier:
        sup_code = payload.supplier_code.strip() if payload.supplier_code and payload.supplier_code.strip() else codes.supplier_code()
        if db.scalar(select(Supplier).where(Supplier.supplier_code == sup_code)) is not None:
            raise ConflictError(f"ID Pemasok '{sup_code}' sudah digunakan.")
        sup = Supplier(
            supplier_code=sup_code,
            name=payload.full_name,
            phone=payload.phone,
            address=payload.address,
            bank_account=payload.bank_account,
            qris_payload=cleaned_qris,
            notes=payload.notes,
            is_active=True,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        db.add(sup)
        db.flush()

    cust: Customer | None = None
    if payload.is_customer:
        cust_code = payload.customer_code.strip() if payload.customer_code and payload.customer_code.strip() else codes.customer_code()
        if db.scalar(select(Customer).where(Customer.customer_code == cust_code)) is not None:
            raise ConflictError(f"ID Pelanggan '{cust_code}' sudah digunakan.")
        cust = Customer(
            customer_code=cust_code,
            full_name=payload.full_name,
            phone=payload.phone,
            address=payload.address,
            is_corporate=payload.is_corporate,
            credit_limit=payload.credit_limit,
            qris_payload=cleaned_qris,
            linked_supplier_id=sup.id if sup else None,
            notes=payload.notes,
            is_active=True,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        db.add(cust)
        db.flush()

    db.commit()
    return _contact_from_pair(cust, sup)


@router.patch("/contacts/{contact_key}", response_model=ContactResponse)
def update_contact(
    contact_key: str,
    payload: ContactUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> ContactResponse:
    if ":" not in contact_key:
        raise DomainError("Format contact_key tidak valid.")
    prefix, raw_id = contact_key.split(":", 1)
    try:
        pk = uuid.UUID(raw_id)
    except ValueError:
        raise DomainError("UUID kontak tidak valid.")

    codes = DocumentCodeGenerator()
    node = NodeOrigin(settings.NODE_ORIGIN)
    cust: Customer | None = None
    sup: Supplier | None = None

    if prefix == "cust":
        cust = db.get(Customer, pk)
        if cust is None:
            raise NotFoundError("Kontak pelanggan tidak ditemukan.")
        sup = db.get(Supplier, cust.linked_supplier_id) if cust.linked_supplier_id else None
    elif prefix == "sup":
        sup = db.get(Supplier, pk)
        if sup is None:
            raise NotFoundError("Kontak pemasok tidak ditemukan.")
        cust = db.scalar(select(Customer).where(Customer.linked_supplier_id == sup.id))
    else:
        raise DomainError("Prefix kontak wajib 'cust' atau 'sup'.")

    # Tambah peran kedua bila diaktifkan (hormati kode pratinjau terkunci bila dikirim)
    if payload.is_supplier is True and sup is None and cust is not None:
        sup_code = payload.supplier_code.strip() if payload.supplier_code and payload.supplier_code.strip() else codes.supplier_code()
        if db.scalar(select(Supplier).where(Supplier.supplier_code == sup_code)) is not None:
            raise ConflictError(f"ID Pemasok '{sup_code}' sudah digunakan.")
        sup = Supplier(
            supplier_code=sup_code,
            name=payload.full_name or cust.full_name,
            phone=payload.phone or cust.phone,
            address=payload.address if payload.address is not None else cust.address,
            bank_account=payload.bank_account,
            qris_payload=payload.qris_payload.strip() if payload.qris_payload and payload.qris_payload.strip() else cust.qris_payload,
            notes=payload.notes if payload.notes is not None else cust.notes,
            is_active=True,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        db.add(sup)
        db.flush()
        cust.linked_supplier_id = sup.id
        cust.sync_status = SyncStatus.PENDING
    if payload.is_customer is True and cust is None and sup is not None:
        cust_code = payload.customer_code.strip() if payload.customer_code and payload.customer_code.strip() else codes.customer_code()
        if db.scalar(select(Customer).where(Customer.customer_code == cust_code)) is not None:
            raise ConflictError(f"ID Pelanggan '{cust_code}' sudah digunakan.")
        cust = Customer(
            customer_code=cust_code,
            full_name=payload.full_name or sup.name,
            phone=payload.phone or (sup.phone or "-"),
            address=payload.address if payload.address is not None else sup.address,
            is_corporate=bool(payload.is_corporate),
            credit_limit=payload.credit_limit if payload.credit_limit is not None else 0,
            qris_payload=payload.qris_payload.strip() if payload.qris_payload and payload.qris_payload.strip() else sup.qris_payload,
            linked_supplier_id=sup.id,
            notes=payload.notes if payload.notes is not None else sup.notes,
            is_active=True,
            node_origin=node,
            sync_status=SyncStatus.PENDING,
        )
        db.add(cust)
        db.flush()

    if cust is not None:
        if payload.full_name is not None:
            cust.full_name = payload.full_name.strip()
        if payload.phone is not None:
            cust.phone = payload.phone.strip()
        if payload.address is not None:
            cust.address = payload.address
        if payload.is_corporate is not None:
            cust.is_corporate = payload.is_corporate
        if payload.credit_limit is not None:
            cust.credit_limit = payload.credit_limit
        if payload.notes is not None:
            cust.notes = payload.notes
        if payload.qris_payload is not None:
            cust.qris_payload = payload.qris_payload.strip() or None
        if payload.is_active is not None:
            cust.is_active = payload.is_active
        cust.sync_status = SyncStatus.PENDING

    if sup is not None:
        if payload.full_name is not None:
            sup.name = payload.full_name.strip()
        if payload.phone is not None:
            sup.phone = payload.phone.strip()
        if payload.address is not None:
            sup.address = payload.address
        if payload.bank_account is not None:
            sup.bank_account = payload.bank_account
        if payload.qris_payload is not None:
            sup.qris_payload = payload.qris_payload.strip() or None
        if payload.notes is not None:
            sup.notes = payload.notes
        if payload.is_active is not None:
            sup.is_active = payload.is_active
        sup.sync_status = SyncStatus.PENDING

    db.commit()
    return _contact_from_pair(cust, sup)


def _serialize_device(
    db: Session,
    device: CustomerDevice,
    cust_map: dict[uuid.UUID, Customer] | None = None,
    brand_map: dict[uuid.UUID, MasterBrand] | None = None,
    stats_map: dict[uuid.UUID, tuple[int, object]] | None = None,
) -> CustomerDeviceResponse:
    cust = cust_map.get(device.customer_id) if cust_map else db.get(Customer, device.customer_id)
    brand = brand_map.get(device.brand_id) if brand_map else db.get(MasterBrand, device.brand_id)
    if stats_map is not None:
        t_count, last_at = stats_map.get(device.id, (0, None))
    else:
        row = db.execute(
            select(func.count(ServiceTicket.id), func.max(ServiceTicket.created_at)).where(
                ServiceTicket.device_id == device.id
            )
        ).one()
        t_count, last_at = int(row[0] or 0), row[1]

    return CustomerDeviceResponse(
        id=device.id,
        device_code=device.device_code,
        customer_id=device.customer_id,
        customer_name=cust.full_name if cust else "-",
        customer_code=cust.customer_code if cust else "-",
        brand_id=device.brand_id,
        brand_name=brand.name if brand else "-",
        device_type_id=device.device_type_id,
        device_type_name=device.device_type.name if device.device_type else None,
        device_model=device.device_model,
        serial_number=device.serial_number,
        asset_label=device.asset_label,
        notes=device.notes,
        is_active=device.is_active,
        ticket_count=t_count,
        last_service_at=last_at,  # type: ignore[arg-type]
        created_at=device.created_at,
    )


@router.get("/devices", response_model=list[CustomerDeviceResponse])
def list_devices(
    customer_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CustomerDeviceResponse]:
    """Daftar unit perangkat pelanggan terdaftar (bisa difilter per pelanggan / scan QR / SN / model)."""
    stmt = select(CustomerDevice).order_by(CustomerDevice.created_at.desc())
    if customer_id is not None:
        stmt = stmt.where(CustomerDevice.customer_id == customer_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CustomerDevice.device_code.ilike(like),
                CustomerDevice.device_model.ilike(like),
                CustomerDevice.serial_number.ilike(like),
                CustomerDevice.asset_label.ilike(like),
            )
        )
    devices = db.scalars(stmt).all()
    if not devices:
        return []

    cust_map = {c.id: c for c in db.scalars(select(Customer)).all()}
    brand_map = {b.id: b for b in db.scalars(select(MasterBrand)).all()}
    stat_rows = db.execute(
        select(
            ServiceTicket.device_id,
            func.count(ServiceTicket.id),
            func.max(ServiceTicket.created_at),
        )
        .where(ServiceTicket.device_id.in_([d.id for d in devices]))
        .group_by(ServiceTicket.device_id)
    ).all()
    stats_map = {r[0]: (int(r[1]), r[2]) for r in stat_rows if r[0] is not None}

    return [_serialize_device(db, d, cust_map, brand_map, stats_map) for d in devices]


@router.post("/devices", response_model=CustomerDeviceResponse, status_code=status.HTTP_201_CREATED)
def create_device(
    payload: CustomerDeviceCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> CustomerDeviceResponse:
    """Daftarkan unit perangkat pelanggan dengan kode QR permanen (DEV-...)."""
    if db.get(Customer, payload.customer_id) is None:
        raise NotFoundError("Pelanggan tidak ditemukan.")
    if db.get(MasterBrand, payload.brand_id) is None:
        raise NotFoundError("Merk perangkat tidak ditemukan.")

    code = (
        payload.device_code.strip()
        if payload.device_code and payload.device_code.strip()
        else DocumentCodeGenerator().device_code()
    )
    if db.scalar(select(CustomerDevice).where(CustomerDevice.device_code == code)) is not None:
        raise ConflictError(f"Kode unit '{code}' sudah digunakan.")

    device = CustomerDevice(
        device_code=code,
        customer_id=payload.customer_id,
        brand_id=payload.brand_id,
        device_type_id=payload.device_type_id,
        device_model=payload.device_model,
        serial_number=payload.serial_number.strip() if payload.serial_number and payload.serial_number.strip() else None,
        asset_label=payload.asset_label.strip() if payload.asset_label and payload.asset_label.strip() else None,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        is_active=True,
        node_origin=NodeOrigin(settings.NODE_ORIGIN),
        sync_status=SyncStatus.PENDING,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return _serialize_device(db, device)


@router.get("/devices/{device_id}/history", response_model=CustomerDeviceHistoryResponse)
def get_device_history(
    device_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CustomerDeviceHistoryResponse:
    """Riwayat servis penuh untuk satu unit perangkat berdasarkan QR permanennya."""
    device = db.get(CustomerDevice, device_id)
    if device is None:
        raise NotFoundError("Unit perangkat tidak ditemukan.")
    tickets = db.scalars(
        select(ServiceTicket)
        .where(ServiceTicket.device_id == device.id)
        .order_by(ServiceTicket.created_at.desc())
    ).all()
    items = [
        DeviceHistoryTicketItem(
            id=t.id,
            ticket_number=t.ticket_number,
            ticket_type=t.ticket_type.value,
            status=t.status.value,
            initial_complaint=t.initial_complaint,
            physical_condition_notes=t.physical_condition_notes,
            diagnosis_damage=t.diagnosis_damage,
            diagnosis_action=t.diagnosis_action,
            diagnosis_ic_location=t.diagnosis_ic_location,
            is_under_warranty=t.is_under_warranty,
            created_at=t.created_at,
            completed_at=t.completed_at,
        )
        for t in tickets
    ]
    return CustomerDeviceHistoryResponse(device=_serialize_device(db, device), tickets=items)
