"""Seluruh Enum baku SynchTech Solution Accounting (Master Blueprint Final v2.0)."""

from __future__ import annotations

from enum import StrEnum


class NodeOrigin(StrEnum):
    PC = "PC"
    GW = "GW"


class SyncStatus(StrEnum):
    PENDING = "PENDING"
    SYNCED = "SYNCED"


class UserRole(StrEnum):
    TEKNISI = "TEKNISI"
    ADMIN_KASIR = "ADMIN_KASIR"
    SPV = "SPV"
    MANAGER = "MANAGER"
    OWNER = "OWNER"


class ItemEntityType(StrEnum):
    BARANG_DAGANG = "BARANG_DAGANG"
    BARANG_OPERASIONAL = "BARANG_OPERASIONAL"
    BARANG_SERVIS = "BARANG_SERVIS"


class OperationalSubType(StrEnum):
    RUTIN_BULANAN = "RUTIN_BULANAN"
    CONSUMABLE = "CONSUMABLE"


class TicketStatus(StrEnum):
    MASUK = "MASUK"
    DIKERJAKAN = "DIKERJAKAN"
    DIAGNOSA = "DIAGNOSA"
    MENUNGGU_PART = "MENUNGGU_PART"
    PERBAIKAN = "PERBAIKAN"
    RUNNING_TEST = "RUNNING_TEST"
    SELESAI = "SELESAI"
    LUNAS = "LUNAS"
    BATAL = "BATAL"

    @property
    def portal_label(self) -> str:
        """Label publik yang diselaraskan untuk halaman /track/{kode_qr_publik}."""
        return _TICKET_PORTAL_LABELS[self]


_TICKET_PORTAL_LABELS: dict[TicketStatus, str] = {
    TicketStatus.MASUK: "Diterima",
    TicketStatus.DIKERJAKAN: "Sedang Dicek",
    TicketStatus.DIAGNOSA: "Sedang Dicek",
    TicketStatus.MENUNGGU_PART: "Menunggu Part",
    TicketStatus.PERBAIKAN: "Perbaikan",
    TicketStatus.RUNNING_TEST: "Quality Control Akhir",
    TicketStatus.SELESAI: "Selesai Siap Diambil",
    TicketStatus.LUNAS: "Sudah Diambil",
    TicketStatus.BATAL: "Dibatalkan",
}


class TicketType(StrEnum):
    REGULER = "REGULER"
    GARANSI_RMA = "GARANSI_RMA"


class PartRequestStatus(StrEnum):
    REQUESTED = "REQUESTED"
    CUSTOMER_CONFIRMED = "CUSTOMER_CONFIRMED"
    APPROVED_SPV = "APPROVED_SPV"
    REJECTED = "REJECTED"
    PO_CREATED = "PO_CREATED"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"


class SparepartQRStatus(StrEnum):
    ORDERED = "ORDERED"
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    INSTALLED = "INSTALLED"
    RETURNED_TO_STOCK = "RETURNED_TO_STOCK"
    DEFECTIVE = "DEFECTIVE"


class PartUsageStatus(StrEnum):
    RESERVED = "RESERVED"
    INSTALLED = "INSTALLED"
    UNRESERVED = "UNRESERVED"
    INVOICED = "INVOICED"


class StockMovementType(StrEnum):
    PURCHASE_IN = "PURCHASE_IN"
    RESERVE_TO_TICKET = "RESERVE_TO_TICKET"
    UNRESERVE_TO_STOCK = "UNRESERVE_TO_STOCK"
    SALE_OUT = "SALE_OUT"
    VOID_RESTORE = "VOID_RESTORE"
    OPNAME_ADJUSTMENT = "OPNAME_ADJUSTMENT"
    RMA_REPLACEMENT = "RMA_REPLACEMENT"


class StockOpnameStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class PurchaseOrderStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    ORDERED = "ORDERED"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"


class PurchaseInvoiceType(StrEnum):
    SPAREPART_INVENTORY = "SPAREPART_INVENTORY"
    OPERATIONAL_EXPENSE = "OPERATIONAL_EXPENSE"


class DocumentStatus(StrEnum):
    POSTED = "POSTED"
    VOIDED = "VOIDED"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    BANK_TRANSFER = "BANK_TRANSFER"
    QRIS = "QRIS"
    CREDIT_AP = "CREDIT_AP"
    RECEIVABLE_AR = "RECEIVABLE_AR"


class DPStatus(StrEnum):
    ACTIVE = "ACTIVE"
    APPLIED = "APPLIED"
    REFUNDED_FULL = "REFUNDED_FULL"
    PARTIAL_CHECK_FEE = "PARTIAL_CHECK_FEE"
    FORFEITED_CHECK_FEE = "FORFEITED_CHECK_FEE"
    VOIDED = "VOIDED"


class SalesInvoiceStatus(StrEnum):
    UNPAID = "UNPAID"
    PARTIAL = "PARTIAL"
    PAID = "PAID"
    VOIDED = "VOIDED"


class SalesItemType(StrEnum):
    SERVICE_FEE = "SERVICE_FEE"
    SPAREPART = "SPAREPART"
    CHECK_FEE = "CHECK_FEE"


class AccountType(StrEnum):
    ASSET = "ASSET"
    LIABILITY = "LIABILITY"
    EQUITY = "EQUITY"
    REVENUE = "REVENUE"
    EXPENSE = "EXPENSE"
    COGS = "COGS"


class NormalBalance(StrEnum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class JournalReferenceType(StrEnum):
    NOTA_DP = "NOTA_DP"
    FAKTUR_BELI_SPAREPART = "FAKTUR_BELI_SPAREPART"
    FAKTUR_BELI_OPERASIONAL = "FAKTUR_BELI_OPERASIONAL"
    FAKTUR_JUAL = "FAKTUR_JUAL"
    BATAL_SERVIS_DP = "BATAL_SERVIS_DP"
    VOID_REVERSAL = "VOID_REVERSAL"
    STOCK_OPNAME = "STOCK_OPNAME"
    OPENING_BALANCE = "OPENING_BALANCE"
    AR_PAYMENT = "AR_PAYMENT"
    AP_PAYMENT = "AP_PAYMENT"
    CASH_TRANSFER = "CASH_TRANSFER"
    PAYROLL_EXPENSE = "PAYROLL_EXPENSE"


class AIProvider(StrEnum):
    OLLAMA = "OLLAMA"
    GEMINI = "GEMINI"
