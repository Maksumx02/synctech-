"""Registry seluruh model ORM SQLAlchemy untuk SynchTech Solution Accounting."""

from app.models.accounting import ChartOfAccount, DailyClosingLog, JournalEntry, JournalLine
from app.models.enums import (
    AccountType,
    AIProvider,
    DocumentStatus,
    DPStatus,
    ItemEntityType,
    JournalReferenceType,
    NodeOrigin,
    NormalBalance,
    OperationalSubType,
    PartRequestStatus,
    PartUsageStatus,
    PaymentMethod,
    PurchaseInvoiceType,
    PurchaseOrderStatus,
    SalesInvoiceStatus,
    SalesItemType,
    SparepartQRStatus,
    StockMovementType,
    StockOpnameStatus,
    SyncStatus,
    TicketStatus,
    TicketType,
    UserRole,
)
from app.models.inventory import (
    Item,
    SparepartUnitQR,
    StockMovement,
    StockOpname,
    StockOpnameLine,
)
from app.models.master_data import (
    CategoryParameterDefinition,
    Customer,
    CustomerDevice,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    Supplier,
)
from app.models.service_tickets import ServiceTicket, TicketPartRequest, TicketPartUsage, TicketStatusHistory
from app.models.sync_ai import AIResponseCache, SyncWatermark
from app.models.transactions import (
    DownPaymentNote,
    PaymentSplit,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseOrder,
    PurchaseOrderItem,
    RecurringExpenseSchedule,
    SalesInvoice,
    SalesInvoiceItem,
)
from app.models.users import AuditLog, User

__all__ = [
    # Enums
    "NodeOrigin",
    "SyncStatus",
    "UserRole",
    "ItemEntityType",
    "OperationalSubType",
    "TicketStatus",
    "TicketType",
    "PartRequestStatus",
    "SparepartQRStatus",
    "PartUsageStatus",
    "StockMovementType",
    "StockOpnameStatus",
    "PurchaseOrderStatus",
    "PurchaseInvoiceType",
    "DocumentStatus",
    "PaymentMethod",
    "DPStatus",
    "SalesInvoiceStatus",
    "SalesItemType",
    "AccountType",
    "NormalBalance",
    "JournalReferenceType",
    "AIProvider",
    # Users & Audit
    "User",
    "AuditLog",
    # Master Data
    "MasterBrand",
    "MasterCategory",
    "MasterDeviceType",
    "CategoryParameterDefinition",
    "Customer",
    "CustomerDevice",
    "Supplier",
    # Accounting
    "ChartOfAccount",
    "JournalEntry",
    "JournalLine",
    "DailyClosingLog",
    # Inventory
    "Item",
    "SparepartUnitQR",
    "StockMovement",
    "StockOpname",
    "StockOpnameLine",
    # Service Tickets
    "ServiceTicket",
    "TicketStatusHistory",
    "TicketPartRequest",
    "TicketPartUsage",
    # Transactions
    "PurchaseOrder",
    "PurchaseOrderItem",
    "PurchaseInvoice",
    "PurchaseInvoiceItem",
    "DownPaymentNote",
    "SalesInvoice",
    "SalesInvoiceItem",
    "PaymentSplit",
    "RecurringExpenseSchedule",
    # Sync & AI Cache
    "SyncWatermark",
    "AIResponseCache",
]
