"""SchedulerService — Pengingat Rutin H-3, Tutup Buku Harian 21:00 WIB & Hook Backup 3-2-1."""

from __future__ import annotations

import subprocess
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    DailyClosingLog,
    DownPaymentNote,
    NodeOrigin,
    ServiceTicket,
    SyncStatus,
    TicketStatus,
)
from app.services.accounting_service import AccountingLedgerService
from app.services.telegram_service import TelegramService
from app.services.transaction_service import TransactionService

ZERO = Decimal("0.00")
DEPLOY_DIR = Path(__file__).resolve().parents[3] / "deploy"


class SchedulerService:
    """Tugas terjadwal Mini Gateway (Blueprint Sec 6.1)."""

    def __init__(self, db: Session, telegram: TelegramService | None = None) -> None:
        self.db = db
        self.telegram = telegram or TelegramService(db)

    def run_recurring_expense_reminder_job(self, today: date | None = None) -> list[str]:
        """Kirim pengingat beban rutin bulanan (H-3) ke Owner."""
        due_list = TransactionService(self.db).list_due_recurring_reminders(today=today)
        if not due_list:
            return []
        lines = [
            f"- {s.name} (Jatuh tempo tgl {s.due_day_of_month}, ~Rp {s.estimated_amount:,.0f})".replace(",", ".")
            for s in due_list
        ]
        msg = "<b>Pengingat Tagihan Rutin (H-3)</b>\n" + "\n".join(lines)
        self.telegram.send_owner_message(msg)
        now = datetime.now(timezone.utc)
        for s in due_list:
            s.last_reminded_at = now
            s.sync_status = SyncStatus.PENDING
        self.db.flush()
        return [s.name for s in due_list]

    def run_daily_closing_job(self, closing_date: date | None = None) -> DailyClosingLog:
        """Tutup Buku Harian (21:00 WIB) secara idempoten ke daily_closing_logs + notif Owner."""
        target_date = closing_date or date.today()
        existing = self.db.scalar(
            select(DailyClosingLog).where(DailyClosingLog.closing_date == target_date)
        )
        if existing is not None:
            return existing

        ledger = AccountingLedgerService(self.db)
        inc = ledger.get_income_statement(start_date=target_date, end_date=target_date)

        day_start = datetime(target_date.year, target_date.month, target_date.day, tzinfo=timezone.utc)
        day_end = datetime(target_date.year, target_date.month, target_date.day, 23, 59, 59, tzinfo=timezone.utc)

        dp_received = Decimal(
            str(
                self.db.scalar(
                    select(func.coalesce(func.sum(DownPaymentNote.amount), 0)).where(
                        DownPaymentNote.created_at >= day_start,
                        DownPaymentNote.created_at <= day_end,
                    )
                )
                or 0
            )
        )
        dp_refunded = Decimal(
            str(
                self.db.scalar(
                    select(func.coalesce(func.sum(DownPaymentNote.refund_amount), 0)).where(
                        DownPaymentNote.settled_at >= day_start,
                        DownPaymentNote.settled_at <= day_end,
                    )
                )
                or 0
            )
        )
        tickets_closed = int(
            self.db.scalar(
                select(func.count(ServiceTicket.id)).where(
                    ServiceTicket.status == TicketStatus.LUNAS,
                    ServiceTicket.updated_at >= day_start,
                    ServiceTicket.updated_at <= day_end,
                )
            )
            or 0
        )

        msg = (
            f"<b>Tutup Buku Harian ({target_date.isoformat()})</b>\n"
            f"Tiket Lunas: {tickets_closed}\n"
            f"Pendapatan: Rp {inc.total_revenue:,.0f}\n"
            f"HPP: Rp {inc.total_cogs:,.0f}\n"
            f"Beban Operasional: Rp {inc.total_operating_expense:,.0f}\n"
            f"<b>Laba Bersih: Rp {inc.net_profit:,.0f}</b>\n"
            f"DP Masuk: Rp {dp_received:,.0f} | Refund DP: Rp {dp_refunded:,.0f}"
        ).replace(",", ".")
        sent = self.telegram.send_owner_message(msg)

        log = DailyClosingLog(
            closing_date=target_date,
            total_revenue=inc.total_revenue,
            total_cogs=inc.total_cogs,
            total_operating_expense=inc.total_operating_expense,
            net_profit=inc.net_profit,
            total_dp_received=dp_received,
            total_dp_refunded=dp_refunded,
            tickets_closed_count=tickets_closed,
            summary_payload={
                "gross_profit": str(inc.gross_profit),
                "node_origin": settings.NODE_ORIGIN,
            },
            sent_to_owner_at=datetime.now(timezone.utc) if sent else None,
            node_origin=NodeOrigin(settings.NODE_ORIGIN),
            sync_status=SyncStatus.PENDING,
        )
        self.db.add(log)
        self.db.flush()
        return log

    @staticmethod
    def run_shell_backup_script(script_name: str) -> tuple[bool, str]:
        script = DEPLOY_DIR / script_name
        if not script.exists():
            return False, f"Skrip backup tidak ditemukan: {script}"
        try:
            proc = subprocess.run(
                ["bash", str(script)],
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            return proc.returncode == 0, (proc.stdout or proc.stderr).strip()
        except Exception as exc:
            return False, str(exc)

    def run_local_snapshot_job(self) -> tuple[bool, str]:
        return self.run_shell_backup_script("backup_local.sh")

    def run_offsite_backup_job(self) -> tuple[bool, str]:
        return self.run_shell_backup_script("backup_offsite_aes256.sh")
