"""DatabaseSeeder idempoten — SynchTech Solution Accounting (Blueprint Final v2.0).

Mengisi akun awal seluruh 5 role RBAC, 18 akun CoA baku, master merk/kategori terkunci
beserta parameter sparepart, pre-loaded consumables & beban rutin (jadwal H-3),
contoh sparepart terstandarisasi, supplier, pelanggan (umum & korporat), dan audit log awal.

Catatan keamanan: kredensial di bawah khusus bootstrap development. Wajib segera ganti
password, PIN, dan token QR kartu saat deployment produksi!
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

# Pastikan folder backend/ masuk sys.path saat dijalankan sebagai script langsung
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Izinkan override DATABASE_URL via CLI sebelum app.core.database menginisialisasi engine
if __name__ == "__main__":
    import os

    _pre_parser = argparse.ArgumentParser(add_help=False)
    _pre_parser.add_argument("--database-url", default=None)
    _pre_args, _ = _pre_parser.parse_known_args()
    if _pre_args.database_url:
        os.environ["DATABASE_URL"] = _pre_args.database_url

from app.core.database import Base, create_db_engine, session_scope
from app.core.security import SecurityManager
from app.models import (
    AccountType,
    AuditLog,
    CategoryParameterDefinition,
    ChartOfAccount,
    Customer,
    CustomerDevice,
    Item,
    ItemEntityType,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    NormalBalance,
    OperationalSubType,
    RecurringExpenseSchedule,
    Supplier,
    SyncStatus,
    User,
    UserRole,
)

# ==============================================================================
# DATA REFERENSI AWAL (SINGLE SOURCE: BLUEPRINT FINAL v2.0)
# ==============================================================================

SEED_USERS: list[dict[str, Any]] = [
    {
        "username": "owner",
        "full_name": "Owner SynchTech",
        "role": UserRole.OWNER,
        "password": "Owner@2026!ChangeMe",
        "pin": "901234",
        "qr_card_token": "SYNCH-CARD-OWNER-DEV01",
    },
    {
        "username": "manager",
        "full_name": "Manager Operasional",
        "role": UserRole.MANAGER,
        "password": "Manager@2026!ChangeMe",
        "pin": "801234",
        "qr_card_token": "SYNCH-CARD-MGR-DEV01",
    },
    {
        "username": "spv",
        "full_name": "Supervisor Bengkel",
        "role": UserRole.SPV,
        "password": "Spv@2026!ChangeMe",
        "pin": "701234",
        "qr_card_token": "SYNCH-CARD-SPV-DEV01",
    },
    {
        "username": "kasir",
        "full_name": "Admin Kasir Depan",
        "role": UserRole.ADMIN_KASIR,
        "password": "Kasir@2026!ChangeMe",
        "pin": "601234",
        "qr_card_token": "SYNCH-CARD-KASIR-DEV01",
    },
    {
        "username": "teknisi1",
        "full_name": "Teknisi Board A",
        "role": UserRole.TEKNISI,
        "password": "Teknisi1@2026!ChangeMe",
        "pin": "112233",
        "qr_card_token": "SYNCH-CARD-TEK1-DEV01",
    },
    {
        "username": "teknisi2",
        "full_name": "Teknisi Board B",
        "role": UserRole.TEKNISI,
        "password": "Teknisi2@2026!ChangeMe",
        "pin": "223344",
        "qr_card_token": "SYNCH-CARD-TEK2-DEV01",
    },
]

SEED_COA: list[tuple[str, str, AccountType, NormalBalance, bool]] = [
    ("1-101", "Kas Tunai (Laci Kasir)", AccountType.ASSET, NormalBalance.DEBIT, True),
    ("1-102", "Rekening Bank Utama (Transfer)", AccountType.ASSET, NormalBalance.DEBIT, True),
    ("1-103", "QRIS Bank", AccountType.ASSET, NormalBalance.DEBIT, True),
    ("1-104", "QRIS DANA", AccountType.ASSET, NormalBalance.DEBIT, True),
    ("1-105", "E-Wallet / Dompet Digital", AccountType.ASSET, NormalBalance.DEBIT, True),
    ("1-201", "Piutang Usaha Pelanggan", AccountType.ASSET, NormalBalance.DEBIT, False),
    ("1-301", "Persediaan Sparepart & Unit Jual", AccountType.ASSET, NormalBalance.DEBIT, False),
    ("2-101", "Hutang Usaha Supplier", AccountType.LIABILITY, NormalBalance.CREDIT, False),
    ("2-201", "Uang Muka Pelanggan (DP Servis)", AccountType.LIABILITY, NormalBalance.CREDIT, False),
    ("3-101", "Modal Pemilik", AccountType.EQUITY, NormalBalance.CREDIT, False),
    ("3-201", "Laba Ditahan", AccountType.EQUITY, NormalBalance.CREDIT, False),
    ("4-101", "Pendapatan Jasa Servis", AccountType.REVENUE, NormalBalance.CREDIT, False),
    ("4-102", "Pendapatan Penjualan Sparepart", AccountType.REVENUE, NormalBalance.CREDIT, False),
    ("4-103", "Pendapatan Jasa Cek / Diagnosa", AccountType.REVENUE, NormalBalance.CREDIT, False),
    ("5-101", "Harga Pokok Penjualan (HPP) Sparepart", AccountType.COGS, NormalBalance.DEBIT, False),
    ("6-101", "Beban Consumables Bengkel", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-102", "Beban Internet / WiFi", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-103", "Beban Listrik PLN", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-104", "Beban Air PDAM", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-105", "Beban Sewa Tempat", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-201", "Beban Gaji Karyawan", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-202", "Beban Honor Magang & Junior", AccountType.EXPENSE, NormalBalance.DEBIT, False),
    ("6-203", "Beban Uang Makan & Transport", AccountType.EXPENSE, NormalBalance.DEBIT, False),
]

SEED_BRANDS: list[str] = [
    "Asus",
    "Lenovo",
    "Acer",
    "HP",
    "Dell",
    "Apple",
    "MSI",
    "Axioo",
    "Toshiba",
    "Universal",
]

SEED_DEVICE_TYPES: list[str] = [
    "Laptop",
    "CPU",
    "Printer",
    "Proyektor",
]

SEED_CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "Keyboard",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [
            {
                "param_order": 1,
                "param_name": "Fitur",
                "allowed_values": ["+Backlit", "Non-Backlit"],
                "format_template": "{value}",
            },
            {
                "param_order": 2,
                "param_name": "Status",
                "allowed_values": ["Sudah Pasang", "Belum Pasang"],
                "format_template": "({value})",
            },
        ],
    },
    {
        "name": "LCD",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [
            {
                "param_order": 1,
                "param_name": "Panel",
                "allowed_values": ["IPS", "TN", "OLED"],
                "format_template": "{value}",
            },
            {
                "param_order": 2,
                "param_name": "Pin",
                "allowed_values": ["30-Pin", "40-Pin"],
                "format_template": "({value})",
            },
        ],
    },
    {
        "name": "Baterai",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [
            {
                "param_order": 1,
                "param_name": "Kondisi",
                "allowed_values": ["Original", "OEM"],
                "format_template": "({value})",
            },
        ],
    },
    {
        "name": "RAM",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [
            {
                "param_order": 1,
                "param_name": "Tipe",
                "allowed_values": ["DDR3L", "DDR4", "DDR5"],
                "format_template": "{value}",
            },
        ],
    },
    {
        "name": "SSD",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [
            {
                "param_order": 1,
                "param_name": "Interface",
                "allowed_values": ["SATA 2.5\"", "M.2 SATA", "M.2 NVMe"],
                "format_template": "{value}",
            },
        ],
    },
    {
        "name": "IC / Komponen Board",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": True,
        "params": [],
    },
    {
        "name": "Unit Laptop Jual",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": False,
        "params": [],
    },
    {
        "name": "Consumables Bengkel",
        "entity_type": ItemEntityType.BARANG_OPERASIONAL,
        "operational_subtype": OperationalSubType.CONSUMABLE,
        "is_sparepart": False,
        "params": [],
    },
    {
        "name": "Utilitas & Rutin Bulanan",
        "entity_type": ItemEntityType.BARANG_OPERASIONAL,
        "operational_subtype": OperationalSubType.RUTIN_BULANAN,
        "is_sparepart": False,
        "params": [],
    },
    {
        "name": "Jasa Servis",
        "entity_type": ItemEntityType.BARANG_SERVIS,
        "operational_subtype": None,
        "is_sparepart": False,
        "params": [],
    },
    {
        "name": "Aksesoris",
        "entity_type": ItemEntityType.BARANG_DAGANG,
        "operational_subtype": None,
        "is_sparepart": False,
        "params": [],
    },
]

SEED_CONSUMABLES: list[dict[str, str]] = [
    {"sku": "OP-CON-001", "series_spec": "Timah Solder 0.8mm", "unit": "roll"},
    {"sku": "OP-CON-002", "series_spec": "Fluks Pasta BGA", "unit": "tube"},
    {"sku": "OP-CON-003", "series_spec": "Cairan Pembersih PCB", "unit": "botol"},
    {"sku": "OP-CON-004", "series_spec": "Lakban Kapton", "unit": "roll"},
    {"sku": "OP-CON-005", "series_spec": "Thermal Paste", "unit": "syringe"},
]

SEED_RECURRING_EXPENSES: list[dict[str, Any]] = [
    {
        "sku": "OP-RTN-001",
        "series_spec": "WiFi Internet",
        "standardized_name": "Tagihan WiFi Internet",
        "account_code": "6-102",
        "schedule_name": "Tagihan WiFi Bulanan",
        "due_day": 20,
        "estimated_amount": Decimal("350000.00"),
    },
    {
        "sku": "OP-RTN-002",
        "series_spec": "Listrik PLN",
        "standardized_name": "Tagihan Listrik PLN",
        "account_code": "6-103",
        "schedule_name": "Tagihan Listrik PLN Bulanan",
        "due_day": 18,
        "estimated_amount": Decimal("600000.00"),
    },
    {
        "sku": "OP-RTN-003",
        "series_spec": "Air PDAM",
        "standardized_name": "Tagihan Air PDAM",
        "account_code": "6-104",
        "schedule_name": "Tagihan Air PDAM Bulanan",
        "due_day": 15,
        "estimated_amount": Decimal("120000.00"),
    },
    {
        "sku": "OP-RTN-004",
        "series_spec": "Sewa Tempat",
        "standardized_name": "Sewa Tempat Workshop",
        "account_code": "6-105",
        "schedule_name": "Sewa Tempat Workshop Bulanan",
        "due_day": 1,
        "estimated_amount": Decimal("2500000.00"),
    },
]

SEED_SAMPLE_SPAREPARTS: list[dict[str, Any]] = [
    {
        "sku": "SP-KBD-ASUS-X441-BL-SP",
        "category_name": "Keyboard",
        "brand_name": "Asus",
        "series_spec": "X441 Tanam",
        "locked_params": {"Fitur": "+Backlit", "Status": "Sudah Pasang"},
        "unit": "pcs",
        "hpp_average": Decimal("185000.00"),
        "default_sell_price": Decimal("325000.00"),
        "default_warranty_days": 30,
        "min_stock_alert": 2,
    },
    {
        "sku": "SP-SSD-UNIV-256-NVME",
        "category_name": "SSD",
        "brand_name": "Universal",
        "series_spec": "256GB",
        "locked_params": {"Interface": "M.2 NVMe"},
        "unit": "pcs",
        "hpp_average": Decimal("275000.00"),
        "default_sell_price": Decimal("425000.00"),
        "default_warranty_days": 90,
        "min_stock_alert": 3,
    },
]

SEED_SERVICES: list[dict[str, Any]] = [
    {
        "sku": "JSA-PC-INSTAL",
        "category_name": "Jasa Servis",
        "series_spec": "Instalasi OS & Driver",
        "standardized_name": "Jasa Instalasi OS & Driver",
        "unit": "jasa",
        "default_sell_price": Decimal("100000.00"),
        "default_warranty_days": 30,
    },
    {
        "sku": "JSA-PC-BOARD",
        "category_name": "Jasa Servis",
        "series_spec": "Servis Motherboard",
        "standardized_name": "Jasa Servis Motherboard",
        "unit": "jasa",
        "default_sell_price": Decimal("350000.00"),
        "default_warranty_days": 30,
    },
]

SEED_ACCESSORIES: list[dict[str, Any]] = [
    {
        "sku": "ACC-PC-MOUSE",
        "category_name": "Aksesoris",
        "brand_name": "Universal",
        "series_spec": "Mouse Wireless Optical",
        "unit": "pcs",
        "default_sell_price": Decimal("85000.00"),
        "default_warranty_days": 30,
        "min_stock_alert": 3,
    },
    {
        "sku": "ACC-PC-ADAPT",
        "category_name": "Aksesoris",
        "brand_name": "Universal",
        "series_spec": "Adaptor Charger Universal 65W",
        "unit": "pcs",
        "default_sell_price": Decimal("185000.00"),
        "default_warranty_days": 30,
        "min_stock_alert": 2,
    },
    {
        "sku": "ACC-PC-HDMI",
        "category_name": "Aksesoris",
        "brand_name": "Universal",
        "series_spec": "Kabel HDMI 1.5m",
        "unit": "pcs",
        "default_sell_price": Decimal("45000.00"),
        "default_warranty_days": 7,
        "min_stock_alert": 5,
    },
]

SEED_SUPPLIERS: list[dict[str, str]] = [
    {
        "supplier_code": "SUP-001",
        "name": "CV Nusantara Part Laptop",
        "phone": "081200001001",
        "address": "Pusat Elektronik Mangga Dua, Jakarta",
        "bank_account": "BCA 1234567890 a/n CV Nusantara Part Laptop",
    },
    {
        "supplier_code": "SUP-002",
        "name": "Toko Komponen Board Jaya",
        "phone": "081200001002",
        "address": "Jl. Teknologi Raya No. 12, Bandung",
        "bank_account": "Mandiri 9876543210 a/n Toko Komponen Board Jaya",
    },
]

SEED_CUSTOMERS: list[dict[str, Any]] = [
    {
        "customer_code": "CUST-WALKIN",
        "full_name": "Pelanggan Umum (Walk-In)",
        "phone": "080000000000",
        "address": "-",
        "is_corporate": False,
        "credit_limit": Decimal("0.00"),
        "notes": "Template pelanggan non-tempo untuk penjualan langsung.",
    },
    {
        "customer_code": "CUST-CORP-001",
        "full_name": "PT Contoh Korporat Sejahtera",
        "phone": "081299990001",
        "address": "Jl. Bisnis Utama No. 88",
        "is_corporate": True,
        "credit_limit": Decimal("10000000.00"),
        "notes": "Akun korporat terdaftar (berhak pembayaran tempo / Piutang Usaha).",
    },
]


class DatabaseSeeder:
    """Seeder OOP idempoten untuk inisialisasi data awal SynchTech."""

    def __init__(self, db: Session, security: SecurityManager | None = None) -> None:
        self.db = db
        self.security = security or SecurityManager()

    def run(self) -> dict[str, int]:
        """Jalankan seluruh tahapan seed secara berurutan dan idempoten."""
        stats: dict[str, int] = {}
        users, stats["users"] = self._seed_users()
        owner = users["owner"]
        spv = users["spv"]

        accounts, stats["chart_of_accounts"] = self._seed_chart_of_accounts()
        brands, stats["master_brands"] = self._seed_brands(owner)
        device_types, stats["master_device_types"] = self._seed_device_types(spv)
        categories, stats["master_categories"], stats["category_parameter_definitions"] = (
            self._seed_categories_and_params(spv)
        )
        stats["consumable_items"] = self._seed_consumables(categories, accounts)
        routine_added, sched_added = self._seed_routine_expenses(categories, accounts)
        stats["routine_items"] = routine_added
        stats["recurring_expense_schedules"] = sched_added
        stats["sample_spareparts"] = self._seed_sample_spareparts(categories, brands)
        stats["sample_accessories"] = self._seed_accessories(categories, brands)
        stats["sample_services"] = self._seed_services(categories)
        stats["suppliers"] = self._seed_suppliers()
        stats["customers"] = self._seed_customers()
        stats["customer_devices"] = self._seed_customer_devices(brands, device_types)
        stats["audit_logs"] = self._seed_initial_audit_log(owner, stats)
        return stats

    def _seed_users(self) -> tuple[dict[str, User], int]:
        users: dict[str, User] = {}
        added = 0
        for row in SEED_USERS:
            existing = self.db.scalar(select(User).where(User.username == row["username"]))
            if existing is not None:
                users[row["username"]] = existing
                continue
            user = User(
                username=row["username"],
                full_name=row["full_name"],
                role=row["role"],
                password_hash=self.security.hash_password(row["password"]),
                qr_card_token=row["qr_card_token"],
                pin_hash=self.security.hash_pin(row["pin"]),
                is_active=True,
                sync_status=SyncStatus.SYNCED,
            )
            self.db.add(user)
            self.db.flush()
            users[row["username"]] = user
            added += 1
        return users, added

    def _seed_chart_of_accounts(self) -> tuple[dict[str, ChartOfAccount], int]:
        accounts: dict[str, ChartOfAccount] = {}
        added = 0
        for code, name, acct_type, normal_balance, is_cash_or_bank in SEED_COA:
            existing = self.db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == code))
            if existing is not None:
                accounts[code] = existing
                continue
            acct = ChartOfAccount(
                code=code,
                name=name,
                account_type=acct_type,
                normal_balance=normal_balance,
                is_system_account=True,
                is_cash_or_bank=is_cash_or_bank,
                opening_balance=Decimal("0.00"),
                is_active=True,
                sync_status=SyncStatus.SYNCED,
            )
            self.db.add(acct)
            self.db.flush()
            accounts[code] = acct
            added += 1
        return accounts, added

    def _seed_brands(self, creator: User) -> tuple[dict[str, MasterBrand], int]:
        brands: dict[str, MasterBrand] = {}
        added = 0
        for name in SEED_BRANDS:
            existing = self.db.scalar(
                select(MasterBrand).where(func.lower(func.trim(MasterBrand.name)) == name.lower())
            )
            if existing is not None:
                brands[name] = existing
                continue
            brand = MasterBrand(
                name=name,
                is_active=True,
                created_by_id=creator.id,
                sync_status=SyncStatus.SYNCED,
            )
            self.db.add(brand)
            self.db.flush()
            brands[name] = brand
            added += 1
        return brands, added

    def _seed_categories_and_params(
        self,
        creator: User,
    ) -> tuple[dict[str, MasterCategory], int, int]:
        categories: dict[str, MasterCategory] = {}
        cat_added = 0
        param_added = 0

        for row in SEED_CATEGORIES:
            existing = self.db.scalar(
                select(MasterCategory).where(
                    func.lower(func.trim(MasterCategory.name)) == row["name"].lower()
                )
            )
            if existing is None:
                category = MasterCategory(
                    name=row["name"],
                    entity_type=row["entity_type"],
                    operational_subtype=row["operational_subtype"],
                    is_sparepart=row["is_sparepart"],
                    is_active=True,
                    created_by_id=creator.id,
                    sync_status=SyncStatus.SYNCED,
                )
                self.db.add(category)
                self.db.flush()
                cat_added += 1
            else:
                category = existing

            categories[row["name"]] = category

            for param in row["params"]:
                existing_param = self.db.scalar(
                    select(CategoryParameterDefinition).where(
                        CategoryParameterDefinition.category_id == category.id,
                        CategoryParameterDefinition.param_order == param["param_order"],
                    )
                )
                if existing_param is not None:
                    continue
                self.db.add(
                    CategoryParameterDefinition(
                        category_id=category.id,
                        param_order=param["param_order"],
                        param_name=param["param_name"],
                        allowed_values=param["allowed_values"],
                        is_required=True,
                        format_template=param["format_template"],
                        sync_status=SyncStatus.SYNCED,
                    )
                )
                param_added += 1

        self.db.flush()
        return categories, cat_added, param_added

    def _seed_consumables(
        self,
        categories: dict[str, MasterCategory],
        accounts: dict[str, ChartOfAccount],
    ) -> int:
        added = 0
        cat = categories["Consumables Bengkel"]
        exp_acct = accounts["6-101"]
        for row in SEED_CONSUMABLES:
            if self.db.scalar(select(Item).where(Item.sku == row["sku"])) is not None:
                continue
            self.db.add(
                Item(
                    sku=row["sku"],
                    entity_type=ItemEntityType.BARANG_OPERASIONAL,
                    operational_subtype=OperationalSubType.CONSUMABLE,
                    category_id=cat.id,
                    brand_id=None,
                    series_spec=row["series_spec"],
                    locked_params={},
                    standardized_name=row["series_spec"],
                    unit=row["unit"],
                    hpp_average=Decimal("0.00"),
                    default_sell_price=Decimal("0.00"),
                    default_warranty_days=0,
                    stock_on_hand=0,
                    stock_reserved=0,
                    min_stock_alert=0,
                    default_expense_account_id=exp_acct.id,
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                )
            )
            added += 1
        self.db.flush()
        return added

    def _seed_routine_expenses(
        self,
        categories: dict[str, MasterCategory],
        accounts: dict[str, ChartOfAccount],
    ) -> tuple[int, int]:
        item_added = 0
        sched_added = 0
        cat = categories["Utilitas & Rutin Bulanan"]

        for row in SEED_RECURRING_EXPENSES:
            exp_acct = accounts[row["account_code"]]
            item = self.db.scalar(select(Item).where(Item.sku == row["sku"]))
            if item is None:
                item = Item(
                    sku=row["sku"],
                    entity_type=ItemEntityType.BARANG_OPERASIONAL,
                    operational_subtype=OperationalSubType.RUTIN_BULANAN,
                    category_id=cat.id,
                    brand_id=None,
                    series_spec=row["series_spec"],
                    locked_params={},
                    standardized_name=row["standardized_name"],
                    unit="bulan",
                    hpp_average=Decimal("0.00"),
                    default_sell_price=Decimal("0.00"),
                    default_warranty_days=0,
                    stock_on_hand=0,
                    stock_reserved=0,
                    min_stock_alert=0,
                    default_expense_account_id=exp_acct.id,
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                )
                self.db.add(item)
                self.db.flush()
                item_added += 1

            existing_sched = self.db.scalar(
                select(RecurringExpenseSchedule).where(
                    RecurringExpenseSchedule.name == row["schedule_name"]
                )
            )
            if existing_sched is None:
                self.db.add(
                    RecurringExpenseSchedule(
                        name=row["schedule_name"],
                        due_day_of_month=row["due_day"],
                        reminder_days_before=3,  # Pengingat H-3 (Blueprint Sec 2)
                        estimated_amount=row["estimated_amount"],
                        item_id=item.id,
                        expense_account_id=exp_acct.id,
                        is_active=True,
                        sync_status=SyncStatus.SYNCED,
                    )
                )
                sched_added += 1

        self.db.flush()
        return item_added, sched_added

    def _seed_sample_spareparts(
        self,
        categories: dict[str, MasterCategory],
        brands: dict[str, MasterBrand],
    ) -> int:
        added = 0
        for row in SEED_SAMPLE_SPAREPARTS:
            if self.db.scalar(select(Item).where(Item.sku == row["sku"])) is not None:
                continue
            category = categories[row["category_name"]]
            brand = brands[row["brand_name"]]
            param_defs = self.db.scalars(
                select(CategoryParameterDefinition)
                .where(CategoryParameterDefinition.category_id == category.id)
                .order_by(CategoryParameterDefinition.param_order)
            ).all()
            std_name = Item.build_standardized_name(
                category_name=category.name,
                brand_name=brand.name,
                series_spec=row["series_spec"],
                locked_params=row["locked_params"],
                param_definitions=param_defs,
            )
            self.db.add(
                Item(
                    sku=row["sku"],
                    entity_type=ItemEntityType.BARANG_DAGANG,
                    operational_subtype=None,
                    category_id=category.id,
                    brand_id=brand.id,
                    series_spec=row["series_spec"],
                    locked_params=row["locked_params"],
                    standardized_name=std_name,
                    unit=row["unit"],
                    hpp_average=row["hpp_average"],
                    default_sell_price=row["default_sell_price"],
                    default_warranty_days=row["default_warranty_days"],
                    stock_on_hand=0,
                    stock_reserved=0,
                    min_stock_alert=row["min_stock_alert"],
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                )
            )
            added += 1
        self.db.flush()
        return added

    def _seed_services(self, categories: dict[str, MasterCategory]) -> int:
        added = 0
        cat = categories["Jasa Servis"]
        for row in SEED_SERVICES:
            if self.db.scalar(select(Item).where(Item.sku == row["sku"])) is not None:
                continue
            self.db.add(
                Item(
                    sku=row["sku"],
                    entity_type=ItemEntityType.BARANG_SERVIS,
                    operational_subtype=None,
                    category_id=cat.id,
                    brand_id=None,
                    series_spec=row["series_spec"],
                    locked_params={},
                    standardized_name=row["standardized_name"],
                    unit=row["unit"],
                    hpp_average=Decimal("0.00"),
                    default_sell_price=row["default_sell_price"],
                    default_warranty_days=row["default_warranty_days"],
                    stock_on_hand=0,
                    stock_reserved=0,
                    min_stock_alert=0,
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                )
            )
            added += 1
        self.db.flush()
        return added

    def _seed_suppliers(self) -> int:
        added = 0
        for row in SEED_SUPPLIERS:
            if self.db.scalar(select(Supplier).where(Supplier.supplier_code == row["supplier_code"])) is not None:
                continue
            self.db.add(Supplier(**row, is_active=True, sync_status=SyncStatus.SYNCED))
            added += 1
        self.db.flush()
        return added

    def _seed_customers(self) -> int:
        added = 0
        for row in SEED_CUSTOMERS:
            if self.db.scalar(select(Customer).where(Customer.customer_code == row["customer_code"])) is not None:
                continue
            self.db.add(Customer(**row, is_active=True, sync_status=SyncStatus.SYNCED))
            added += 1
        self.db.flush()
        return added

    def _seed_device_types(self, spv: User) -> tuple[dict[str, MasterDeviceType], int]:
        dt_map: dict[str, MasterDeviceType] = {}
        added = 0
        for name in SEED_DEVICE_TYPES:
            existing = self.db.scalar(select(MasterDeviceType).where(func.lower(MasterDeviceType.name) == name.lower()))
            if existing is not None:
                dt_map[name] = existing
                continue
            dt = MasterDeviceType(name=name, is_active=True, created_by_id=spv.id, sync_status=SyncStatus.SYNCED)
            self.db.add(dt)
            self.db.flush()
            dt_map[name] = dt
            added += 1
        return dt_map, added

    def _seed_accessories(
        self,
        categories: dict[str, MasterCategory],
        brands: dict[str, MasterBrand],
    ) -> int:
        added = 0
        cat = categories["Aksesoris"]
        for row in SEED_ACCESSORIES:
            if self.db.scalar(select(Item).where(Item.sku == row["sku"])) is not None:
                continue
            brand = brands.get(row["brand_name"])
            self.db.add(
                Item(
                    sku=row["sku"],
                    entity_type=ItemEntityType.BARANG_DAGANG,
                    operational_subtype=None,
                    category_id=cat.id,
                    brand_id=brand.id if brand else None,
                    series_spec=row["series_spec"],
                    locked_params={},
                    standardized_name=row["series_spec"],
                    unit=row["unit"],
                    hpp_average=Decimal("0.00"),
                    default_sell_price=row["default_sell_price"],
                    default_warranty_days=row["default_warranty_days"],
                    stock_on_hand=0,
                    stock_reserved=0,
                    min_stock_alert=row["min_stock_alert"],
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                )
            )
            added += 1
        self.db.flush()
        return added

    def _seed_customer_devices(
        self,
        brands: dict[str, MasterBrand],
        device_types: dict[str, MasterDeviceType],
    ) -> int:
        corp = self.db.scalar(select(Customer).where(Customer.customer_code == "CUST-CORP-001"))
        lenovo = brands.get("Lenovo")
        laptop_dt = device_types.get("Laptop")
        if corp is None or lenovo is None:
            return 0
        samples = [
            {
                "device_code": "DEV-PC-FCT001",
                "device_model": "ThinkPad T14 Gen 2",
                "serial_number": "PF2-FCT-001",
                "asset_label": "Pabrik Line A #01",
                "notes": "Unit laptop produksi identik (tempel stiker QR untuk riwayat servis).",
            },
            {
                "device_code": "DEV-PC-FCT002",
                "device_model": "ThinkPad T14 Gen 2",
                "serial_number": "PF2-FCT-002",
                "asset_label": "Pabrik Line A #02",
                "notes": "Unit laptop produksi identik (tempel stiker QR untuk riwayat servis).",
            },
        ]
        added = 0
        for row in samples:
            if self.db.scalar(select(CustomerDevice).where(CustomerDevice.device_code == row["device_code"])) is not None:
                continue
            self.db.add(
                CustomerDevice(
                    customer_id=corp.id,
                    brand_id=lenovo.id,
                    device_type_id=laptop_dt.id if laptop_dt else None,
                    is_active=True,
                    sync_status=SyncStatus.SYNCED,
                    **row,
                )
            )
            added += 1
        self.db.flush()
        return added

    def _seed_initial_audit_log(self, owner: User, stats: dict[str, int]) -> int:
        existing = self.db.scalar(
            select(AuditLog).where(
                AuditLog.action == "SYSTEM_SEED_COMPLETED",
                AuditLog.entity_type == "SYSTEM",
            )
        )
        if existing is not None:
            return 0
        self.db.add(
            AuditLog(
                actor_id=owner.id,
                actor_role="SYSTEM",
                action="SYSTEM_SEED_COMPLETED",
                entity_type="SYSTEM",
                reason="Inisialisasi akun RBAC dan master data awal sesuai Blueprint Final v2.0.",
                after_data=dict(stats),
                sync_status=SyncStatus.SYNCED,
            )
        )
        self.db.flush()
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed data awal SynchTech Solution Accounting.")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Override DATABASE_URL dari .env (mis. sqlite:///./dev.db).",
    )
    parser.add_argument(
        "--create-tables",
        action="store_true",
        help="Buat tabel via Base.metadata.create_all() sebelum seeding (khusus dev/SQLite).",
    )
    args = parser.parse_args()

    db_engine = create_db_engine(args.database_url)
    if args.create_tables:
        Base.metadata.create_all(bind=db_engine)

    factory = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=db_engine)
    with session_scope(factory) as db:
        summary = DatabaseSeeder(db).run()

    print("Seeding SynchTech selesai (idempoten):")
    for key, count in summary.items():
        print(f"  - {key}: +{count} baris baru")


if __name__ == "__main__":
    main()
