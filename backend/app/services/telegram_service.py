"""TelegramNotificationService & handler perintah Bot Telegram RBAC."""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ServiceTicket, TicketStatus, User, UserRole
from app.services.accounting_service import AccountingLedgerService
from app.services.ai_service import DualAIService


class TelegramService:
    """Mengirim notifikasi Telegram & menangani perintah bot interaktif berbasis RBAC."""

    def __init__(self, db: Session, *, http_client: httpx.Client | None = None) -> None:
        self.db = db
        self._client = http_client

    @property
    def _bot_token(self) -> str:
        return settings.TELEGRAM_BOT_TOKEN.strip()

    def send_message(self, chat_id: str, text: str) -> bool:
        if not self._bot_token or not chat_id.strip():
            return False
        url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        payload = {"chat_id": chat_id.strip(), "text": text, "parse_mode": "HTML"}
        try:
            if self._client is not None:
                res = self._client.post(url, json=payload, timeout=10.0)
                return res.status_code == 200
            with httpx.Client(timeout=10.0) as client:
                res = client.post(url, json=payload)
                return res.status_code == 200
        except Exception:
            return False

    def broadcast_new_ticket(self, ticket: ServiceTicket) -> int:
        """Broadcast tiket MASUK baru ke seluruh teknisi aktif yang memiliki telegram_chat_id."""
        technicians = self.db.scalars(
            select(User).where(
                User.role == UserRole.TEKNISI,
                User.is_active.is_(True),
                User.telegram_chat_id.is_not(None),
            )
        ).all()
        msg = (
            f"<b>Tiket Baru di Bursa</b>\n"
            f"No: <code>{ticket.ticket_number}</code>\n"
            f"Unit: {ticket.device_model}\n"
            f"Keluhan: {ticket.initial_complaint}"
        )
        sent = 0
        for tech in technicians:
            if tech.telegram_chat_id and self.send_message(tech.telegram_chat_id, msg):
                sent += 1
        return sent

    def send_owner_message(self, text: str) -> bool:
        chat_id = settings.TELEGRAM_OWNER_CHAT_ID.strip()
        if not chat_id:
            owner = self.db.scalar(
                select(User).where(User.role == UserRole.OWNER, User.telegram_chat_id.is_not(None))
            )
            chat_id = owner.telegram_chat_id if owner and owner.telegram_chat_id else ""
        return self.send_message(chat_id, text) if chat_id else False

    def handle_command(self, chat_id: str, text: str) -> str:
        """Pemrosesan perintah bot interaktif terproteksi RBAC berdasarkan telegram_chat_id."""
        cmd_raw = (text or "").strip()
        if not cmd_raw:
            return "Perintah kosong."
        parts = cmd_raw.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        user = self.db.scalar(
            select(User).where(User.telegram_chat_id == str(chat_id), User.is_active.is_(True))
        )
        is_owner_env = bool(settings.TELEGRAM_OWNER_CHAT_ID.strip()) and str(chat_id) == settings.TELEGRAM_OWNER_CHAT_ID.strip()

        if user is None and not is_owner_env:
            return "Akses ditolak: chat_id Telegram Anda belum terdaftar pada akun staf SynchTech."

        role = user.role if user is not None else UserRole.OWNER

        if cmd in ("/start", "/help"):
            return (
                f"Halo! Anda login sebagai <b>{role.value}</b>.\n"
                "Perintah tersedia:\n"
                "- /status : status node & AI lokal\n"
                "- /bursa : daftar tiket MASUK belum diklaim\n"
                "- /laporan : ringkasan Laba-Rugi & Kas (Owner)\n"
                "- /tanya &lt;pertanyaan&gt; : Konsol AI Keuangan Ollama (Owner)"
            )

        if cmd == "/status":
            ai_status = DualAIService(self.db, http_client=self._client).get_status()
            return (
                f"Node: <b>{settings.NODE_ORIGIN}</b>\n"
                f"AI Lokal (Ollama): <b>{ai_status.ollama_status}</b> ({ai_status.ollama_model})\n"
                f"Cloud AI (Gemini): <b>{'AKTIF' if ai_status.gemini_configured else 'NONAKTIF'}</b>"
            )

        if cmd == "/bursa":
            tickets = self.db.scalars(
                select(ServiceTicket)
                .where(ServiceTicket.status == TicketStatus.MASUK, ServiceTicket.technician_id.is_(None))
                .order_by(ServiceTicket.created_at.asc())
                .limit(10)
            ).all()
            if not tickets:
                return "Bursa tiket kosong saat ini."
            lines = [f"- <code>{t.ticket_number}</code>: {t.device_model} ({t.initial_complaint})" for t in tickets]
            return "<b>Bursa Tiket Terbuka:</b>\n" + "\n".join(lines)

        if cmd == "/laporan":
            if role != UserRole.OWNER:
                return "Akses ditolak: /laporan hanya dapat diakses oleh Owner."
            ledger = AccountingLedgerService(self.db)
            inc = ledger.get_income_statement()
            cf = ledger.get_cash_flow_report()
            return (
                "<b>Ringkasan Keuangan SynchTech</b>\n"
                f"Pendapatan: Rp {inc.total_revenue:,.0f}\n"
                f"HPP: Rp {inc.total_cogs:,.0f}\n"
                f"Beban Operasional: Rp {inc.total_operating_expense:,.0f}\n"
                f"<b>Laba Bersih: Rp {inc.net_profit:,.0f}</b>\n"
                f"Arus Kas Bersih: Rp {cf.net_cash_flow:,.0f}"
            ).replace(",", ".")

        if cmd == "/tanya":
            if role != UserRole.OWNER:
                return "Akses ditolak: /tanya (AI Keuangan) hanya dapat diakses oleh Owner."
            if not arg:
                return "Gunakan format: /tanya berapa laba bersih hari ini?"
            res = DualAIService(self.db, http_client=self._client).query_owner_finance(arg)
            return f"[{res.status}] {res.answer}"

        return "Perintah tidak dikenal. Ketik /help untuk melihat daftar perintah."
