"""ServiceReminderManager — Pengingat Servis Proaktif 3-Kategori (diadaptasi dari service-track-master).

Aturan murni tanpa dependensi UI:
1. BELUM_DIGARAP : Status == MASUK (belum diklaim teknisi).
2. TERLAMBAT     : Status in (DIKERJAKAN, DIAGNOSA, PERBAIKAN, RUNNING_TEST) & now > estimated_due_at.
3. BELUM_DIAMBIL : Status == SELESAI & belum diambil > 7 hari sejak selesai.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Customer, MasterBrand, ServiceTicket, TicketStatus, User, UserRole
from app.schemas.tickets import ReminderItemResponse, ReminderSummaryResponse
from app.services.ticket_service import parse_duration_to_due_at

ACTIVE_WORK_STATUSES: frozenset[TicketStatus] = frozenset({
    TicketStatus.DIKERJAKAN,
    TicketStatus.DIAGNOSA,
    TicketStatus.PERBAIKAN,
    TicketStatus.RUNNING_TEST,
})

REMINDER_SORT_PRIORITY: dict[str, int] = {
    "TERLAMBAT": 0,
    "BELUM_DIAMBIL": 1,
    "BELUM_DIGARAP": 2,
}


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def evaluate_ticket_reminder(
    ticket: ServiceTicket,
    *,
    now: datetime,
    customer_name: str,
    customer_phone: str | None,
    brand_name: str,
) -> ReminderItemResponse | None:
    """Evaluasi satu tiket servis terhadap 3 aturan pengingat (fungsi murni & mudah diuji)."""
    now_utc = _ensure_utc(now)
    created_utc = _ensure_utc(ticket.created_at)
    device_label = f"{brand_name} {ticket.device_model}".strip()

    if ticket.status in (TicketStatus.LUNAS, TicketStatus.BATAL, TicketStatus.MENUNGGU_PART):
        return None

    # Aturan 1: Status MASUK -> BELUM_DIGARAP
    if ticket.status == TicketStatus.MASUK:
        days_waiting = max(0, int((now_utc - created_utc).total_seconds() // 86400))
        msg = (
            f"Menunggu antrean pengerjaan ({days_waiting} hari)"
            if days_waiting > 0
            else "Unit baru masuk hari ini, belum digarap"
        )
        return ReminderItemResponse(
            ticket_id=ticket.id,
            ticket_number=ticket.ticket_number,
            device_code=ticket.device_code,
            customer_name=customer_name,
            customer_phone=customer_phone,
            device_label=device_label,
            status=ticket.status,
            kind="BELUM_DIGARAP",
            kind_label="Belum Digarap",
            days_elapsed=days_waiting,
            estimated_due_at=ticket.estimated_due_at,
            message=msg,
        )

    # Aturan 2: Dikerjakan/Diagnosa/Perbaikan/Running Test melewati tenggat -> TERLAMBAT
    if ticket.status in ACTIVE_WORK_STATUSES:
        due_at = ticket.estimated_due_at or parse_duration_to_due_at(ticket.estimated_duration, created_utc)
        if due_at is not None:
            due_utc = _ensure_utc(due_at)
            if now_utc > due_utc:
                late_days = max(0, int((now_utc - due_utc).total_seconds() // 86400))
                msg = (
                    f"Melewati estimasi selesai ({late_days} hari terlambat)"
                    if late_days > 0
                    else "Melewati batas waktu estimasi selesai hari ini"
                )
                return ReminderItemResponse(
                    ticket_id=ticket.id,
                    ticket_number=ticket.ticket_number,
                    device_code=ticket.device_code,
                    customer_name=customer_name,
                    customer_phone=customer_phone,
                    device_label=device_label,
                    status=ticket.status,
                    kind="TERLAMBAT",
                    kind_label="Terlambat",
                    days_elapsed=late_days,
                    estimated_due_at=due_utc,
                    message=msg,
                )
        return None

    # Aturan 3: SELESAI belum diambil > 7 hari -> BELUM_DIAMBIL
    if ticket.status == TicketStatus.SELESAI:
        done_ref = _ensure_utc(ticket.completed_at or ticket.updated_at)
        elapsed = now_utc - done_ref
        if elapsed > timedelta(days=7):
            days_done = int(elapsed.total_seconds() // 86400)
            return ReminderItemResponse(
                ticket_id=ticket.id,
                ticket_number=ticket.ticket_number,
                device_code=ticket.device_code,
                customer_name=customer_name,
                customer_phone=customer_phone,
                device_label=device_label,
                status=ticket.status,
                kind="BELUM_DIAMBIL",
                kind_label="Belum Diambil (>7 Hari)",
                days_elapsed=days_done,
                estimated_due_at=ticket.estimated_due_at,
                message=f"Selesai {days_done} hari lalu, belum diambil pelanggan",
            )

    return None


class ServiceReminderManager:
    """Mengumpulkan ringkasan pengingat aktif sesuai hak akses user."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_summary(
        self,
        actor: User,
        *,
        now: datetime | None = None,
    ) -> ReminderSummaryResponse:
        ref_now = _ensure_utc(now or datetime.now(timezone.utc))
        tickets = self.db.scalars(
            select(ServiceTicket)
            .where(
                ServiceTicket.status.notin_([
                    TicketStatus.LUNAS,
                    TicketStatus.BATAL,
                    TicketStatus.MENUNGGU_PART,
                ])
            )
            .order_by(ServiceTicket.created_at.asc())
        ).all()

        customers = {c.id: c for c in self.db.scalars(select(Customer)).all()}
        brands = {b.id: b.name for b in self.db.scalars(select(MasterBrand)).all()}

        is_tech = actor.role == UserRole.TEKNISI
        items: list[ReminderItemResponse] = []

        for t in tickets:
            if is_tech:
                # Teknisi hanya melihat bursa belum digarap & tiket terlambat miliknya sendiri
                if t.status == TicketStatus.SELESAI:
                    continue
                if t.status in ACTIVE_WORK_STATUSES and t.technician_id != actor.id:
                    continue

            cust = customers.get(t.customer_id)
            brand_name = brands.get(t.brand_id, "")
            evaluated = evaluate_ticket_reminder(
                t,
                now=ref_now,
                customer_name=cust.full_name if cust else "-",
                customer_phone=None if is_tech else (cust.phone if cust else None),
                brand_name=brand_name,
            )
            if evaluated is not None:
                items.append(evaluated)

        items.sort(key=lambda r: (REMINDER_SORT_PRIORITY.get(r.kind, 9), -r.days_elapsed))
        belum_digarap = sum(1 for i in items if i.kind == "BELUM_DIGARAP")
        terlambat = sum(1 for i in items if i.kind == "TERLAMBAT")
        belum_diambil = sum(1 for i in items if i.kind == "BELUM_DIAMBIL")

        return ReminderSummaryResponse(
            total=len(items),
            belum_digarap_count=belum_digarap,
            terlambat_count=terlambat,
            belum_diambil_count=belum_diambil,
            items=items,
        )
