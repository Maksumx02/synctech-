"""Router Tiket Servis (Bursa Tiket, Self-Assign, SOP, Auto-PO/QR, Unreserve, Interupsi, & RMA)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.rbac import KASIR_UP, RBACPolicy, SPV_UP, TEKNISI_OR_SPV_UP
from app.models import PartRequestStatus, ServiceTicket, TicketPartRequest, TicketPartUsage, User
from app.schemas.tickets import (
    PartRequestApproveRequest,
    PartRequestCreateRequest,
    PartRequestRejectRequest,
    PartRequestResponse,
    PartReserveRequest,
    PartUnreserveRequest,
    ReminderSummaryResponse,
    TicketApprovePartResponse,
    TicketCancelRequest,
    TicketCancelResponse,
    TicketCreateRequest,
    TicketDiagnosisRequest,
    TicketFinishRequest,
    TicketPartUsageResponse,
    TicketPartUsageTechnicianResponse,
    TicketResponse,
    TicketStatusHistoryResponse,
    TicketTechnicianResponse,
    WarrantyRMACreateRequest,
    WhatsAppLinkResponse,
)
from app.services.exceptions import NotFoundError
from app.services.reminder_service import ServiceReminderManager
from app.services.ticket_service import ServiceTicketManager

router = APIRouter(prefix="/api/tickets", tags=["Service Tickets"])


def _serialize_ticket(ticket: ServiceTicket, user: User) -> dict:
    if RBACPolicy.can_view_hpp(user.role):
        return TicketResponse.model_validate(ticket).model_dump(mode="json")
    return TicketTechnicianResponse.model_validate(ticket).model_dump(mode="json")


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> TicketResponse:
    ticket = ServiceTicketManager(db).create_ticket(payload, actor)
    db.commit()
    db.refresh(ticket)
    return TicketResponse.model_validate(ticket)


@router.get("")
def list_tickets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = db.scalars(select(ServiceTicket).order_by(ServiceTicket.created_at.desc())).all()
    return [_serialize_ticket(t, current_user) for t in rows]


@router.get("/pool")
def list_open_pool(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = ServiceTicketManager(db).list_open_pool()
    return [_serialize_ticket(t, current_user) for t in rows]


@router.get("/reminders", response_model=ReminderSummaryResponse)
def get_service_reminders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReminderSummaryResponse:
    """Daftar pengingat servis proaktif 3-kategori (Belum Digarap, Terlambat, Belum Diambil >7 Hari)."""
    return ServiceReminderManager(db).get_summary(current_user)


@router.get("/part-requests", response_model=list[PartRequestResponse])
def list_all_part_requests(
    status_filter: PartRequestStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> list[PartRequestResponse]:
    """Antrean lintas tiket untuk Konfirmasi Pelanggan (Kasir) & Approval PO/QR (SPV+)."""
    stmt = select(TicketPartRequest).order_by(TicketPartRequest.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(TicketPartRequest.status == status_filter)
    rows = db.scalars(stmt).all()
    return [PartRequestResponse.model_validate(r) for r in rows]


@router.get("/{ticket_id}")
def get_ticket(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    ticket = db.get(ServiceTicket, ticket_id)
    if ticket is None:
        raise NotFoundError("Tiket servis tidak ditemukan.")
    return _serialize_ticket(ticket, current_user)


@router.post("/{ticket_id}/claim")
def claim_ticket(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    ticket = ServiceTicketManager(db).claim_ticket(ticket_id, actor)
    db.commit()
    db.refresh(ticket)
    return _serialize_ticket(ticket, actor)


@router.post("/{ticket_id}/diagnosis")
def update_diagnosis(
    ticket_id: uuid.UUID,
    payload: TicketDiagnosisRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    ticket = ServiceTicketManager(db).update_diagnosis(ticket_id, payload, actor)
    db.commit()
    db.refresh(ticket)
    return _serialize_ticket(ticket, actor)


@router.post("/{ticket_id}/part-requests", response_model=PartRequestResponse, status_code=status.HTTP_201_CREATED)
def create_part_request(
    ticket_id: uuid.UUID,
    payload: PartRequestCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> PartRequestResponse:
    req = ServiceTicketManager(db).request_part(ticket_id, payload, actor)
    db.commit()
    db.refresh(req)
    return PartRequestResponse.model_validate(req)


@router.get("/{ticket_id}/part-requests", response_model=list[PartRequestResponse])
def list_part_requests(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PartRequestResponse]:
    rows = db.scalars(
        select(TicketPartRequest)
        .where(TicketPartRequest.ticket_id == ticket_id)
        .order_by(TicketPartRequest.created_at.desc())
    ).all()
    return [PartRequestResponse.model_validate(r) for r in rows]


@router.post("/part-requests/{request_id}/confirm-customer", response_model=PartRequestResponse)
def confirm_part_customer(
    request_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> PartRequestResponse:
    req = ServiceTicketManager(db).confirm_part_customer(request_id, actor)
    db.commit()
    db.refresh(req)
    return PartRequestResponse.model_validate(req)


@router.post("/part-requests/{request_id}/approve", response_model=TicketApprovePartResponse)
def approve_part_request(
    request_id: uuid.UUID,
    payload: PartRequestApproveRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> TicketApprovePartResponse:
    req, po, qr_codes = ServiceTicketManager(db).approve_part_request_spv(request_id, payload, actor)
    db.commit()
    db.refresh(req)
    return TicketApprovePartResponse(
        part_request=PartRequestResponse.model_validate(req),
        purchase_order_id=po.id,
        purchase_order_number=po.po_number,
        generated_qr_codes=qr_codes,
    )


@router.post("/part-requests/{request_id}/reject", response_model=PartRequestResponse)
def reject_part_request(
    request_id: uuid.UUID,
    payload: PartRequestRejectRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*SPV_UP)),
) -> PartRequestResponse:
    req = ServiceTicketManager(db).reject_part_request(request_id, payload.reason, actor)
    db.commit()
    db.refresh(req)
    return PartRequestResponse.model_validate(req)


@router.post("/{ticket_id}/reserve-part")
def reserve_part(
    ticket_id: uuid.UUID,
    payload: PartReserveRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    usage = ServiceTicketManager(db).reserve_part_to_ticket(ticket_id, payload, actor)
    db.commit()
    db.refresh(usage)
    if RBACPolicy.can_view_hpp(actor.role):
        return TicketPartUsageResponse.model_validate(usage).model_dump(mode="json")
    return TicketPartUsageTechnicianResponse.model_validate(usage).model_dump(mode="json")


@router.get("/{ticket_id}/part-usages")
def list_part_usages(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = db.scalars(
        select(TicketPartUsage)
        .where(TicketPartUsage.ticket_id == ticket_id)
        .order_by(TicketPartUsage.created_at.asc())
    ).all()
    if RBACPolicy.can_view_hpp(current_user.role):
        return [TicketPartUsageResponse.model_validate(u).model_dump(mode="json") for u in rows]
    return [TicketPartUsageTechnicianResponse.model_validate(u).model_dump(mode="json") for u in rows]


@router.post("/part-usages/{usage_id}/unreserve")
def unreserve_part(
    usage_id: uuid.UUID,
    payload: PartUnreserveRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    usage = ServiceTicketManager(db).unreserve_part(usage_id, payload.reason, actor)
    db.commit()
    db.refresh(usage)
    if RBACPolicy.can_view_hpp(actor.role):
        return TicketPartUsageResponse.model_validate(usage).model_dump(mode="json")
    return TicketPartUsageTechnicianResponse.model_validate(usage).model_dump(mode="json")


@router.post("/{ticket_id}/running-test")
def start_running_test(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    ticket = ServiceTicketManager(db).start_running_test(ticket_id, actor)
    db.commit()
    db.refresh(ticket)
    return _serialize_ticket(ticket, actor)


@router.post("/{ticket_id}/finish")
def finish_ticket(
    ticket_id: uuid.UUID,
    payload: TicketFinishRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> dict:
    ticket = ServiceTicketManager(db).finish_ticket(ticket_id, payload, actor)
    db.commit()
    db.refresh(ticket)
    return _serialize_ticket(ticket, actor)


@router.post("/{ticket_id}/cancel", response_model=TicketCancelResponse)
def cancel_ticket(
    ticket_id: uuid.UUID,
    payload: TicketCancelRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> TicketCancelResponse:
    result = ServiceTicketManager(db).cancel_ticket(ticket_id, payload.reason, actor)
    db.commit()
    return result


@router.post("/{ticket_id}/unit-arrived")
def mark_unit_arrived(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> dict:
    """Tandai unit pelanggan (mode indent part) sudah dibawa ke toko untuk pemasangan."""
    ticket = ServiceTicketManager(db).mark_unit_arrived(ticket_id, actor)
    db.commit()
    db.refresh(ticket)
    return _serialize_ticket(ticket, actor)


@router.post("/rma", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_warranty_rma(
    payload: WarrantyRMACreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*KASIR_UP)),
) -> TicketResponse:
    ticket = ServiceTicketManager(db).create_warranty_rma(payload, actor)
    db.commit()
    db.refresh(ticket)
    return TicketResponse.model_validate(ticket)


@router.get("/{ticket_id}/history", response_model=list[TicketStatusHistoryResponse])
def get_ticket_status_history(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[TicketStatusHistoryResponse]:
    """Timeline kronologis perubahan status tiket servis."""
    return ServiceTicketManager(db).list_status_history(ticket_id)


@router.get("/{ticket_id}/whatsapp-link", response_model=WhatsAppLinkResponse)
def get_whatsapp_link(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> WhatsAppLinkResponse:
    return ServiceTicketManager(db).build_whatsapp_link(ticket_id)
