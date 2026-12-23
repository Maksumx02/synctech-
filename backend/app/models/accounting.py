"""Model ORM Akuntansi Double-Entry (Chart of Accounts, Jurnal, Tutup Buku Harian)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import JSONBType, MoneyType, SyncableEntityMixin, enum_column
from app.models.enums import AccountType, JournalReferenceType, NormalBalance

if TYPE_CHECKING:
    from app.models.users import User


class ChartOfAccount(SyncableEntityMixin, Base):
    """Struktur akun (CoA) baku. Hanya Owner yang berhak mengubah struktur akun."""

    __tablename__ = "chart_of_accounts"
    __table_args__ = (
        CheckConstraint(
            "account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE', 'COGS')",
            name="valid_account_type",
        ),
        CheckConstraint("normal_balance IN ('DEBIT', 'CREDIT')", name="valid_normal_balance"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[AccountType] = mapped_column(
        enum_column(AccountType, length=16),
        nullable=False,
        index=True,
    )
    normal_balance: Mapped[NormalBalance] = mapped_column(
        enum_column(NormalBalance, length=10),
        nullable=False,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    is_system_account: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_cash_or_bank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    opening_balance: Mapped[Decimal] = mapped_column(
        MoneyType,
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    parent: Mapped["ChartOfAccount | None"] = relationship(
        "ChartOfAccount",
        remote_side="ChartOfAccount.id",
        back_populates="children",
    )
    children: Mapped[list["ChartOfAccount"]] = relationship(
        "ChartOfAccount",
        back_populates="parent",
        lazy="select",
    )
    journal_lines: Mapped[list["JournalLine"]] = relationship(
        "JournalLine",
        back_populates="account",
        lazy="select",
    )


class JournalEntry(SyncableEntityMixin, Base):
    """Header jurnal double-entry (SUM Debit = SUM Kredit divalidasi trigger deferred)."""

    __tablename__ = "journal_entries"
    __table_args__ = (
        CheckConstraint(
            "reference_type IN ('NOTA_DP', 'FAKTUR_BELI_SPAREPART', 'FAKTUR_BELI_OPERASIONAL', "
            "'FAKTUR_JUAL', 'BATAL_SERVIS_DP', 'VOID_REVERSAL', 'STOCK_OPNAME', "
            "'OPENING_BALANCE', 'AR_PAYMENT', 'AP_PAYMENT', 'CASH_TRANSFER', 'PAYROLL_EXPENSE')",
            name="valid_reference_type",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    journal_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reference_type: Mapped[JournalReferenceType] = mapped_column(
        enum_column(JournalReferenceType, length=32),
        nullable=False,
        index=True,
    )
    reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    is_reversal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    reversed_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    is_posted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_id])
    reversed_entry: Mapped["JournalEntry | None"] = relationship(
        "JournalEntry",
        remote_side="JournalEntry.id",
        foreign_keys=[reversed_entry_id],
    )
    lines: Mapped[list["JournalLine"]] = relationship(
        "JournalLine",
        back_populates="journal_entry",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class JournalLine(SyncableEntityMixin, Base):
    """Baris detail jurnal: wajib eksklusif debit > 0 atau credit > 0."""

    __tablename__ = "journal_lines"
    __table_args__ = (
        CheckConstraint("debit >= 0 AND credit >= 0", name="non_negative_amounts"),
        CheckConstraint(
            "(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)",
            name="exclusive_debit_or_credit",
        ),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    journal_entry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chart_of_accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    debit: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    credit: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    memo: Mapped[str | None] = mapped_column(String(255), nullable=True)

    journal_entry: Mapped["JournalEntry"] = relationship("JournalEntry", back_populates="lines")
    account: Mapped["ChartOfAccount"] = relationship("ChartOfAccount", back_populates="journal_lines")


class DailyClosingLog(SyncableEntityMixin, Base):
    """Ringkasan Tutup Buku Harian (21:00 WIB) yang dikirim Mini Gateway ke Owner."""

    __tablename__ = "daily_closing_logs"
    __table_args__ = (
        CheckConstraint("tickets_closed_count >= 0", name="non_negative_ticket_count"),
        CheckConstraint("node_origin IN ('PC', 'GW')", name="valid_node_origin"),
        CheckConstraint("sync_status IN ('PENDING', 'SYNCED')", name="valid_sync_status"),
    )

    closing_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    total_revenue: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_cogs: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_operating_expense: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    net_profit: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_dp_received: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_dp_refunded: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"), server_default="0.00")
    tickets_closed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    summary_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    sent_to_owner_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
