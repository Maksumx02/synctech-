"""Router Generator QR PNG On-the-Fly berbasis BytesIO (zero file temp di disk)."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.rbac import OWNER_ONLY
from app.models import SalesInvoice, ServiceTicket, User
from app.services.code_generator import DocumentCodeGenerator
from app.services.exceptions import NotFoundError
from app.services.qr_service import QRCodeService

router = APIRouter(prefix="/api/qr", tags=["QR Generator (BytesIO)"])
qr_service = QRCodeService()


def _png_response(payload_data: str) -> Response:
    png_bytes = qr_service.generate_png_bytes(payload_data)
    return Response(content=png_bytes, media_type="image/png")


@router.get("/render")
def qr_render_arbitrary(
    data: str = Query(min_length=1, max_length=512),
    _: User = Depends(get_current_user),
) -> Response:
    """Render QR/QRIS dinamis untuk elemen layout Desain Faktur & Kartu Kontak."""
    return _png_response(data)


NextCodeKind = Literal[
    "customer",
    "supplier",
    "item",
    "service",
    "ticket",
    "sales_invoice",
    "purchase_invoice",
    "dp",
    "user_card",
    "device",
]


@router.get("/next-code")
def qr_next_code(
    kind: NextCodeKind = Query(...),
    _: User = Depends(get_current_user),
) -> dict[str, str]:
    """Generate pratinjau ID / nomor dokumen otomatis untuk ditampilkan di form input beserta QR mini."""
    gen = DocumentCodeGenerator()
    mapping = {
        "customer": gen.customer_code,
        "supplier": gen.supplier_code,
        "item": lambda: gen.item_sku("BRG"),
        "service": lambda: gen.item_sku("JSA"),
        "ticket": gen.ticket_number,
        "sales_invoice": gen.sales_invoice_number,
        "purchase_invoice": gen.purchase_invoice_number,
        "dp": gen.dp_number,
        "user_card": gen.user_card_code,
        "device": gen.device_code,
    }
    return {"kind": kind, "code": mapping[kind]()}


@router.get("/ticket/{ticket_id}/public")
def qr_ticket_public(ticket_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    ticket = db.get(ServiceTicket, ticket_id)
    if ticket is None:
        raise NotFoundError("Tiket tidak ditemukan.")
    return _png_response(qr_service.build_public_tracking_url(ticket.public_qr_token))


@router.get("/ticket/{ticket_id}/unit")
def qr_ticket_unit(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    ticket = db.get(ServiceTicket, ticket_id)
    if ticket is None:
        raise NotFoundError("Tiket tidak ditemukan.")
    return _png_response(ticket.unit_qr_code)


@router.get("/ticket/{ticket_id}/receipt")
def qr_ticket_receipt(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    ticket = db.get(ServiceTicket, ticket_id)
    if ticket is None:
        raise NotFoundError("Tiket tidak ditemukan.")
    return _png_response(ticket.receipt_qr_code)


@router.get("/part/{qr_code}")
def qr_part_label(
    qr_code: str,
    _: User = Depends(get_current_user),
) -> Response:
    return _png_response(qr_code)


@router.get("/invoice/{invoice_id}/warranty")
def qr_invoice_warranty(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    inv = db.get(SalesInvoice, invoice_id)
    if inv is None:
        raise NotFoundError("Faktur Jual tidak ditemukan.")
    return _png_response(inv.warranty_qr_code)


@router.get("/user/{user_id}/card")
def qr_user_card(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Akun pengguna tidak ditemukan.")
    return _png_response(user.qr_card_token)
