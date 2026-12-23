"""SystemSelfTestRunner — Software Testing Internal terisolasi (SQLite in-memory).

Menjalankan 11 skenario uji nyata atas seluruh fungsi operasional, perhitungan akuntansi,
multi-item Penjualan/Pembelian, RBAC, sanitasi PII AI, dan integritas double-entry ledger
tanpa pernah menyentuh database produksi/dev.db.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, create_db_engine
from app.core.rbac import RBACPolicy
from app.core.security import SecurityManager
from app.models import (
    ChartOfAccount,
    Customer,
    Item,
    JournalEntry,
    MasterBrand,
    MasterCategory,
    MasterDeviceType,
    PaymentMethod,
    PurchaseInvoiceType,
    SalesItemType,
    Supplier,
    TicketStatus,
    User,
    UserRole,
)
from app.schemas.accounting import CashBankTransferRequest, PayrollPaymentCreateRequest
from app.schemas.tickets import (
    PartRequestApproveRequest,
    PartRequestCreateRequest,
    PartReserveRequest,
    TicketCreateRequest,
    TicketDiagnosisRequest,
    TicketFinishRequest,
    WarrantyRMACreateRequest,
)
from app.schemas.transactions import (
    DownPaymentCreateRequest,
    DownPaymentSettleCancelRequest,
    PaymentSplitInput,
    PurchaseInvoiceCreateRequest,
    PurchaseInvoiceItemInput,
    SalesCheckoutItemInput,
    SalesInvoiceCheckoutRequest,
)
from app.services.accounting_service import AccountingLedgerService
from app.services.ai_service import PIISanitizer
from app.services.exceptions import DomainError
from app.services.inventory_service import InventoryService
from app.services.reminder_service import ServiceReminderManager
from app.services.ticket_service import ServiceTicketManager
from app.services.transaction_service import TransactionService
from seed import DatabaseSeeder

ZERO = Decimal("0.00")


def _fmt_rp(val: Decimal | int | float) -> str:
    return f"Rp {int(round(float(val))):,}".replace(",", ".")


class SystemSelfTestRunner:
    """Menjalankan pengujian menyeluruh di database SQLite in-memory terisolasi."""

    def run_all(self) -> dict[str, Any]:
        started_all = time.perf_counter()
        engine = create_db_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)
        results: list[dict[str, Any]] = []

        try:
            with SessionLocal() as db:
                DatabaseSeeder(db, SecurityManager()).run()
                db.commit()

                # Ambil referensi master hasil seed
                owner = db.scalar(select(User).where(User.username == "owner"))
                manager = db.scalar(select(User).where(User.username == "manager"))
                spv = db.scalar(select(User).where(User.username == "spv"))
                kasir = db.scalar(select(User).where(User.username == "kasir"))
                teknisi = db.scalar(select(User).where(User.username == "teknisi1"))
                assert owner and manager and spv and kasir and teknisi

                brand_asus = db.scalar(select(MasterBrand).where(MasterBrand.name == "Asus"))
                cat_kbd = db.scalar(select(MasterCategory).where(MasterCategory.name == "Keyboard"))
                dt_laptop = db.scalar(select(MasterDeviceType).where(MasterDeviceType.name == "Laptop"))
                cust_walkin = db.scalar(select(Customer).where(Customer.customer_code == "CUST-WALKIN"))
                cust_corp = db.scalar(select(Customer).where(Customer.customer_code == "CUST-CORP-001"))
                supplier = db.scalar(select(Supplier).limit(1))
                item_kbd = db.scalar(select(Item).where(Item.sku == "SP-KBD-ASUS-X441-BL-SP"))
                item_ssd = db.scalar(select(Item).where(Item.sku == "SP-SSD-UNIV-256-NVME"))
                item_mouse = db.scalar(select(Item).where(Item.sku == "ACC-PC-MOUSE"))
                item_timah = db.scalar(select(Item).where(Item.sku == "OP-CON-001"))
                acct_kas = db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == "1-101"))
                acct_bank = db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == "1-102"))
                acct_qris = db.scalar(select(ChartOfAccount).where(ChartOfAccount.code == "1-103"))
                assert all([
                    brand_asus, cat_kbd, dt_laptop, cust_walkin, cust_corp,
                    item_kbd, item_ssd, item_mouse, item_timah,
                    acct_kas, acct_bank, acct_qris,
                ])

                tickets_svc = ServiceTicketManager(db)
                tx_svc = TransactionService(db)
                ledger_svc = AccountingLedgerService(db)
                inv_svc = InventoryService(db)

                # State lintas skenario di dalam DB in-memory
                state: dict[str, Any] = {}

                def run_case(
                    code: str,
                    module: str,
                    title: str,
                    formula: str,
                    fn: Callable[[], tuple[bool, str, str, str]],
                ) -> None:
                    t0 = time.perf_counter()
                    try:
                        passed, expected, actual, details = fn()
                    except Exception as exc:
                        passed = False
                        expected = "Tidak ada error"
                        actual = f"{type(exc).__name__}: {exc}"
                        details = str(exc)
                    dur_ms = round((time.perf_counter() - t0) * 1000, 2)
                    results.append({
                        "code": code,
                        "module": module,
                        "title": title,
                        "formula": formula,
                        "expected": expected,
                        "actual": actual,
                        "details": details,
                        "passed": passed,
                        "duration_ms": dur_ms,
                    })

                # ST-01: Master Data, Parameter Terkunci & Penamaan Otomatis + Unit Persisten
                def st_01() -> tuple[bool, str, str, str]:
                    params = inv_svc.validate_locked_params(
                        cat_kbd, {"Fitur": "+Backlit", "Status": "Sudah Pasang"}
                    )
                    std_name = Item.build_standardized_name(
                        category_name=cat_kbd.name,
                        brand_name=brand_asus.name,
                        series_spec="X441 Tanam",
                        locked_params=params,
                        param_definitions=cat_kbd.parameter_definitions,
                    )
                    ticket = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            device_type_id=dt_laptop.id,
                            brand_id=brand_asus.id,
                            device_model="X441U",
                            serial_number="SN-TEST-001",
                            accessories_included="Charger / Adaptor, Tas / Sleeve",
                            initial_complaint="Keyboard rusak & minta cek menyeluruh",
                            estimated_duration="3 Hari",
                            estimated_service_fee=Decimal("150000.00"),
                        ),
                        kasir,
                    )
                    db.flush()
                    state["main_ticket"] = ticket
                    expected = "Keyboard Asus X441 Tanam +Backlit (Sudah Pasang) & unit DEV-..."
                    ok = (
                        std_name == "Keyboard Asus X441 Tanam +Backlit (Sudah Pasang)"
                        and ticket.device_id is not None
                        and bool(ticket.device_code and ticket.device_code.startswith("DEV-"))
                    )
                    return ok, expected, f"{std_name} | {ticket.device_code}", "Nama baku & stiker unit persisten DEV-... terbentuk otomatis."

                run_case(
                    "ST-01",
                    "Master & Unit",
                    "Parameter Terkunci, Penamaan Otomatis & Unit Persisten",
                    "[Kategori] + [Merk] + [Seri] + [Param 1] + [Param 2]",
                    st_01,
                )

                # ST-02: Pembelian Multi-Item (2 Barang) + Alokasi Ongkir Proporsional ke HPP
                def st_02() -> tuple[bool, str, str, str]:
                    pb = tx_svc.create_purchase_invoice(
                        PurchaseInvoiceCreateRequest(
                            invoice_type=PurchaseInvoiceType.SPAREPART_INVENTORY,
                            supplier_id=supplier.id if supplier else None,
                            payment_method=PaymentMethod.BANK_TRANSFER,
                            account_id=acct_bank.id,
                            shipping_cost=Decimal("30000.00"),
                            items=[
                                PurchaseInvoiceItemInput(
                                    item_id=item_kbd.id,
                                    quantity=1,
                                    unit_price=Decimal("100000.00"),
                                ),
                                PurchaseInvoiceItemInput(
                                    item_id=item_ssd.id,
                                    quantity=1,
                                    unit_price=Decimal("200000.00"),
                                ),
                            ],
                        ),
                        kasir,
                    )
                    db.flush()
                    ship0 = pb.items[0].allocated_shipping
                    ship1 = pb.items[1].allocated_shipping
                    hpp0 = pb.items[0].effective_unit_hpp
                    hpp1 = pb.items[1].effective_unit_hpp
                    state["pb_multi"] = pb
                    ok = (
                        len(pb.items) == 2
                        and ship0 == Decimal("10000.00")
                        and ship1 == Decimal("20000.00")
                        and hpp0 == Decimal("110000.00")
                        and hpp1 == Decimal("220000.00")
                        and pb.total_amount == Decimal("330000.00")
                    )
                    return (
                        ok,
                        "Ongkir 10rb/20rb, HPP 110rb/220rb, Total Rp 330.000",
                        f"Ongkir {_fmt_rp(ship0)}/{_fmt_rp(ship1)}, HPP {_fmt_rp(hpp0)}/{_fmt_rp(hpp1)}, Total {_fmt_rp(pb.total_amount)}",
                        "Faktur beli multi-item mengalokasikan ongkir proporsional tepat ke HPP masing-masing barang.",
                    )

                run_case(
                    "ST-02",
                    "Pembelian Multi-Item",
                    "Pembelian 2 Barang + Alokasi Ongkir Proporsional ke HPP",
                    "Ongkir_i = Ongkir × (Subtotal_i / Subtotal_Total); HPP_i = (Subtotal_i + Ongkir_i) / Qty_i",
                    st_02,
                )

                # ST-03: Pembelian Operasional / Consumables -> Langsung Beban 6-101 (stok tetap 0)
                def st_03() -> tuple[bool, str, str, str]:
                    stock_before = item_timah.stock_on_hand
                    pb_op = tx_svc.create_purchase_invoice(
                        PurchaseInvoiceCreateRequest(
                            invoice_type=PurchaseInvoiceType.OPERATIONAL_EXPENSE,
                            payment_method=PaymentMethod.CASH,
                            account_id=acct_kas.id,
                            items=[
                                PurchaseInvoiceItemInput(
                                    item_id=item_timah.id,
                                    quantity=2,
                                    unit_price=Decimal("25000.00"),
                                ),
                            ],
                        ),
                        kasir,
                    )
                    db.flush()
                    db.refresh(item_timah)
                    ok = (
                        pb_op.total_amount == Decimal("50000.00")
                        and item_timah.stock_on_hand == stock_before
                    )
                    return (
                        ok,
                        "Total Rp 50.000 masuk Beban 6-101, stok tetap 0",
                        f"Total {_fmt_rp(pb_op.total_amount)}, stok {item_timah.stock_on_hand}",
                        "Consumables langsung dibukukan ke beban operasional tanpa menambah persediaan dagang.",
                    )

                run_case(
                    "ST-03",
                    "Operasional",
                    "Pembelian Consumables Langsung ke Beban (Non-Inventory)",
                    "Debit Beban Operasional (6-101) / Kredit Kas (1-101), ΔStok = 0",
                    st_03,
                )

                # ST-04: Siklus Servis (Bursa -> Self-Assign -> SOP Gatekeeper -> Request/PO/QR -> QC)
                def st_04() -> tuple[bool, str, str, str]:
                    t = state["main_ticket"]
                    tickets_svc.claim_ticket(t.id, teknisi)
                    sop_blocked = False
                    try:
                        tickets_svc.start_running_test(t.id, teknisi)
                    except DomainError:
                        sop_blocked = True
                    tickets_svc.update_diagnosis(
                        t.id,
                        TicketDiagnosisRequest(
                            diagnosis_damage="Short 19V/3V-5V",
                            diagnosis_action="Ganti IC, Jumper Jalur",
                            diagnosis_ic_location="PU401",
                            diagnosis_notes="Jalur keypad & IC charger dicek",
                        ),
                        teknisi,
                    )
                    req = tickets_svc.request_part(
                        t.id,
                        PartRequestCreateRequest(
                            item_id=item_kbd.id,
                            category_id=cat_kbd.id,
                            brand_id=brand_asus.id,
                            series_spec="X441 Tanam",
                            locked_params={"Fitur": "+Backlit", "Status": "Sudah Pasang"},
                            quantity=1,
                            estimated_sell_price=Decimal("325000.00"),
                        ),
                        teknisi,
                    )
                    tickets_svc.confirm_part_customer(req.id, kasir)
                    _, po, qr_codes = tickets_svc.approve_part_request_spv(
                        req.id,
                        PartRequestApproveRequest(
                            supplier_id=supplier.id if supplier else None,
                            estimated_unit_cost=Decimal("110000.00"),
                        ),
                        spv,
                    )
                    tickets_svc.reserve_part_to_ticket(
                        t.id,
                        PartReserveRequest(
                            item_id=item_kbd.id,
                            quantity=1,
                            unit_sell_price=Decimal("325000.00"),
                            warranty_days=30,
                        ),
                        teknisi,
                    )
                    tickets_svc.start_running_test(t.id, teknisi)
                    tickets_svc.finish_ticket(t.id, TicketFinishRequest(is_interrupted=False), teknisi)
                    db.flush()
                    ok = (
                        sop_blocked
                        and len(qr_codes) == 1
                        and qr_codes[0].startswith("PART-")
                        and "-PO-" in po.po_number
                        and t.status == TicketStatus.SELESAI
                    )
                    return (
                        ok,
                        "SOP blokir diagnosa kosong, Auto-PO & QR terbit, status SELESAI",
                        f"SOP={sop_blocked}, {po.po_number}, {qr_codes[0]}, Status={t.status.value}",
                        "Seluruh transisi bursa tiket hingga Running Test & Selesai berjalan sesuai SOP.",
                    )

                run_case(
                    "ST-04",
                    "Servis & SOP",
                    "Self-Assign, SOP Gatekeeper, Auto-PO/QR & Running Test",
                    "MASUK → DIKERJAKAN → DIAGNOSA → MENUNGGU_PART → PERBAIKAN → RUNNING_TEST → SELESAI",
                    st_04,
                )

                # ST-05: Penjualan Multi-Item (Jasa + Part + Aksesoris) + Diskon + Auto-Potong DP + Split
                def st_05() -> tuple[bool, str, str, str]:
                    t = state["main_ticket"]
                    # Pastikan mouse wireless memiliki stok untuk penjualan tambahan multi-item
                    tx_svc.create_purchase_invoice(
                        PurchaseInvoiceCreateRequest(
                            invoice_type=PurchaseInvoiceType.SPAREPART_INVENTORY,
                            payment_method=PaymentMethod.CASH,
                            account_id=acct_kas.id,
                            items=[
                                PurchaseInvoiceItemInput(
                                    item_id=item_mouse.id,
                                    quantity=2,
                                    unit_price=Decimal("40000.00"),
                                )
                            ],
                        ),
                        kasir,
                    )
                    dp = tx_svc.create_down_payment(
                        DownPaymentCreateRequest(
                            ticket_id=t.id,
                            amount=Decimal("100000.00"),
                            payment_method=PaymentMethod.QRIS,
                            account_id=acct_qris.id,
                        ),
                        kasir,
                    )
                    sales_inv = tx_svc.checkout_sales_invoice(
                        SalesInvoiceCheckoutRequest(
                            receipt_qr_code=t.receipt_qr_code,
                            service_fee=Decimal("150000.00"),
                            service_warranty_days=30,
                            discount_amount=Decimal("25000.00"),
                            extra_items=[
                                SalesCheckoutItemInput(
                                    item_type=SalesItemType.SPAREPART,
                                    item_id=item_mouse.id,
                                    description=item_mouse.standardized_name,
                                    quantity=1,
                                    unit_price=Decimal("75000.00"),
                                    warranty_days=30,
                                )
                            ],
                            payment_splits=[
                                PaymentSplitInput(
                                    payment_method=PaymentMethod.CASH,
                                    account_id=acct_kas.id,
                                    amount=Decimal("225000.00"),
                                ),
                                PaymentSplitInput(
                                    payment_method=PaymentMethod.QRIS,
                                    account_id=acct_qris.id,
                                    amount=Decimal("200000.00"),
                                ),
                            ],
                        ),
                        kasir,
                    )
                    db.flush()
                    state["main_invoice"] = sales_inv
                    state["main_dp"] = dp
                    expected_hpp = Decimal("150000.00")  # Keyboard 110rb + Mouse 40rb
                    ok = (
                        sales_inv.grand_total == Decimal("525000.00")
                        and sales_inv.dp_deducted_amount == Decimal("100000.00")
                        and sales_inv.net_payable_amount == Decimal("425000.00")
                        and sales_inv.total_hpp == expected_hpp
                        and sales_inv.warranty_qr_code.startswith("WAR-")
                        and len(sales_inv.items) == 3
                    )
                    return (
                        ok,
                        "Total Rp 525.000, Potong DP Rp 100.000, Sisa Rp 425.000, HPP Rp 150.000 (3 baris)",
                        f"Total {_fmt_rp(sales_inv.grand_total)}, DP {_fmt_rp(sales_inv.dp_deducted_amount)}, Sisa {_fmt_rp(sales_inv.net_payable_amount)}, HPP {_fmt_rp(sales_inv.total_hpp)} ({len(sales_inv.items)} baris)",
                        "Multi-item penjualan (jasa + sparepart unit + aksesoris) memotong DP otomatis & split payment presisi.",
                    )

                run_case(
                    "ST-05",
                    "Penjualan Multi-Item",
                    "Jasa + Part + Aksesoris, Diskon, Auto-Potong DP & Split Payment",
                    "Grand = Jasa + Part + Ekstra - Diskon; Sisa = Grand - DP = Tunai + QRIS",
                    st_05,
                )

                # ST-06: Mode Indent Part (Unit Tidak Ditinggal) + DP Wajib -> Unit Tiba
                def st_06() -> tuple[bool, str, str, str]:
                    indent_t = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            device_type_id=dt_laptop.id,
                            brand_id=brand_asus.id,
                            device_model="Vivobook 14",
                            unit_left_at_shop=False,
                            indent_part_name="LCD 14 Inch FHD IPS",
                            initial_complaint="LCD pecah, unit dibawa pulang sambil tunggu part",
                            estimated_part_cost=Decimal("650000.00"),
                        ),
                        kasir,
                    )
                    tx_svc.create_down_payment(
                        DownPaymentCreateRequest(
                            ticket_id=indent_t.id,
                            amount=Decimal("300000.00"),
                            payment_method=PaymentMethod.BANK_TRANSFER,
                            account_id=acct_bank.id,
                        ),
                        kasir,
                    )
                    db.flush()
                    before_status = indent_t.status
                    in_pool_before = any(x.id == indent_t.id for x in tickets_svc.list_open_pool())
                    tickets_svc.mark_unit_arrived(indent_t.id, kasir)
                    db.flush()
                    after_status = indent_t.status
                    in_pool_after = any(x.id == indent_t.id for x in tickets_svc.list_open_pool())
                    ok = (
                        before_status == TicketStatus.MENUNGGU_PART
                        and not in_pool_before
                        and after_status == TicketStatus.MASUK
                        and in_pool_after
                    )
                    return (
                        ok,
                        "MENUNGGU_PART (luar bursa) → Unit Tiba → MASUK (bursa)",
                        f"{before_status.value} (pool={in_pool_before}) → {after_status.value} (pool={in_pool_after})",
                        "Unit indent tidak membebani antrean teknisi sampai unit benar-benar tiba di toko.",
                    )

                run_case(
                    "ST-06",
                    "Indent Part",
                    "Unit Tidak Ditinggal + DP Wajib → Transisi Unit Tiba",
                    "Indent: status=MENUNGGU_PART; Unit Tiba: status=MASUK (bursa teknisi)",
                    st_06,
                )

                # ST-07: Batal Servis + Auto-Unreserve Part + Refund/Potong Biaya Cek DP
                def st_07() -> tuple[bool, str, str, str]:
                    cancel_t = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            brand_id=brand_asus.id,
                            device_model="ROG G14",
                            initial_complaint="Mati total, batal karena biaya",
                        ),
                        kasir,
                    )
                    tickets_svc.claim_ticket(cancel_t.id, teknisi)
                    tickets_svc.reserve_part_to_ticket(
                        cancel_t.id,
                        PartReserveRequest(item_id=item_ssd.id, quantity=1),
                        teknisi,
                    )
                    dp_c = tx_svc.create_down_payment(
                        DownPaymentCreateRequest(
                            ticket_id=cancel_t.id,
                            amount=Decimal("100000.00"),
                            payment_method=PaymentMethod.CASH,
                            account_id=acct_kas.id,
                        ),
                        kasir,
                    )
                    cancel_res = tickets_svc.cancel_ticket(cancel_t.id, "Pelanggan batal servis", kasir)
                    settled = tx_svc.settle_cancelled_dp(
                        dp_c.id,
                        DownPaymentSettleCancelRequest(
                            refund_amount=Decimal("70000.00"),
                            check_fee_amount=Decimal("30000.00"),
                            refund_method=PaymentMethod.CASH,
                            account_id=acct_kas.id,
                            settlement_notes="Potong biaya cek 30rb",
                        ),
                        kasir,
                    )
                    db.flush()
                    db.refresh(item_ssd)
                    ok = (
                        cancel_res.unreserved_part_count == 1
                        and item_ssd.stock_reserved == 0
                        and item_ssd.stock_on_hand == 1
                        and settled.refund_amount == Decimal("70000.00")
                        and settled.check_fee_amount == Decimal("30000.00")
                    )
                    return (
                        ok,
                        "1 part unreserve, stok SSD 1 available, Refund 70rb + Cek 30rb",
                        f"Unreserve={cancel_res.unreserved_part_count}, Stok={item_ssd.stock_available}, Refund={_fmt_rp(settled.refund_amount)}, Cek={_fmt_rp(settled.check_fee_amount)}",
                        "Pembatalan tiket mengembalikan stok reserved ke gudang & menyelesaikan saldo DP.",
                    )

                run_case(
                    "ST-07",
                    "Batal & DP",
                    "Batal Servis, Auto-Unreserve Part & Refund/Biaya Cek DP",
                    "Refund + Biaya Cek == Saldo DP; ΔReserved = -Qty",
                    st_07,
                )

                # ST-08: Piutang Korporat, Void/Retur Faktur Jual & Klaim Garansi RMA (Jasa Rp 0)
                def st_08() -> tuple[bool, str, str, str]:
                    corp_inv = tx_svc.checkout_sales_invoice(
                        SalesInvoiceCheckoutRequest(
                            customer_id=cust_corp.id,
                            service_fee=Decimal("200000.00"),
                            service_warranty_days=30,
                            payment_splits=[
                                PaymentSplitInput(
                                    payment_method=PaymentMethod.RECEIVABLE_AR,
                                    amount=Decimal("200000.00"),
                                )
                            ],
                        ),
                        kasir,
                    )
                    db.flush()
                    rma_ticket = tickets_svc.create_warranty_rma(
                        WarrantyRMACreateRequest(
                            parent_sales_invoice_id=corp_inv.id,
                            complaint="Klaim ulang dalam masa garansi 30 hari",
                        ),
                        kasir,
                    )
                    # Uji Void/Retur Faktur barang langsung (membalik jurnal & pulihkan stok mouse)
                    db.refresh(item_mouse)
                    mouse_before = item_mouse.stock_on_hand
                    mouse_inv = tx_svc.checkout_sales_invoice(
                        SalesInvoiceCheckoutRequest(
                            customer_id=cust_walkin.id,
                            extra_items=[
                                SalesCheckoutItemInput(
                                    item_type=SalesItemType.SPAREPART,
                                    item_id=item_mouse.id,
                                    description=item_mouse.standardized_name,
                                    quantity=1,
                                    unit_price=Decimal("75000.00"),
                                    warranty_days=30,
                                )
                            ],
                            payment_splits=[
                                PaymentSplitInput(
                                    payment_method=PaymentMethod.CASH,
                                    account_id=acct_kas.id,
                                    amount=Decimal("75000.00"),
                                )
                            ],
                        ),
                        kasir,
                    )
                    tx_svc.void_sales_invoice(mouse_inv.id, "Salah input qty uji sistem", spv)
                    db.flush()
                    db.refresh(item_mouse)
                    ok = (
                        corp_inv.receivable_amount == Decimal("200000.00")
                        and rma_ticket.is_under_warranty
                        and rma_ticket.estimated_service_fee == ZERO
                        and item_mouse.stock_on_hand == mouse_before
                        and mouse_inv.void_journal_entry_id is not None
                    )
                    return (
                        ok,
                        "Piutang 200rb, RMA Jasa Rp 0, Void pulihkan stok mouse & jurnal pembalik",
                        f"AR={_fmt_rp(corp_inv.receivable_amount)}, RMA={_fmt_rp(rma_ticket.estimated_service_fee)}, Stok={item_mouse.stock_on_hand}/{mouse_before}",
                        "Piutang korporat, garansi RMA aktif, dan retur/void berjalan presisi.",
                    )

                run_case(
                    "ST-08",
                    "AR, Retur & RMA",
                    "Piutang Korporat, Void/Retur Faktur & Klaim Garansi RMA",
                    "RMA aktif: Jasa = Rp 0; Void: Jurnal Pembalik + ΔStok = +Qty",
                    st_08,
                )

                # ST-09: Penggajian (6-201..6-203) & Transfer Kas -> Bank
                def st_09() -> tuple[bool, str, str, str]:
                    p_gaji = ledger_svc.record_payroll_payment(
                        PayrollPaymentCreateRequest(
                            category="GAJI",
                            recipient_name="Teknisi Senior",
                            amount=Decimal("3000000.00"),
                            account_id=acct_bank.id,
                            period_label="Des 2026",
                        ),
                        owner,
                    )
                    p_honor = ledger_svc.record_payroll_payment(
                        PayrollPaymentCreateRequest(
                            category="HONOR",
                            recipient_name="Magang SMK",
                            amount=Decimal("750000.00"),
                            account_id=acct_kas.id,
                            period_label="Des 2026",
                        ),
                        manager,
                    )
                    p_makan = ledger_svc.record_payroll_payment(
                        PayrollPaymentCreateRequest(
                            category="UANG_MAKAN",
                            recipient_name="Tim Harian",
                            amount=Decimal("150000.00"),
                            account_id=acct_kas.id,
                        ),
                        kasir,
                    )
                    trf = ledger_svc.transfer_cash_bank(
                        CashBankTransferRequest(
                            from_account_id=acct_kas.id,
                            to_account_id=acct_bank.id,
                            amount=Decimal("500000.00"),
                            notes="Setoran kas harian ke bank",
                        ),
                        owner,
                    )
                    db.flush()
                    total_pay = p_gaji.amount + p_honor.amount + p_makan.amount
                    ok = (
                        total_pay == Decimal("3900000.00")
                        and trf.id is not None
                    )
                    return (
                        ok,
                        "Total Payroll Rp 3.900.000 (6-201..6-203) & Transfer Rp 500.000",
                        f"Payroll {_fmt_rp(total_pay)}, Jurnal Transfer {trf.journal_number}",
                        "Beban gaji, honor, uang makan, dan pindah buku kas-bank tercatat seimbang.",
                    )

                run_case(
                    "ST-09",
                    "Akun & Payroll",
                    "Penggajian (6-201..6-203) & Transfer Antar Akun Kas/Bank",
                    "Debit 6-201/6-202/6-203 / Kredit Kas-Bank; Transfer Debit Tujuan / Kredit Sumber",
                    st_09,
                )

                # ST-10: Integritas Double-Entry Ledger, Neraca & Laba Bersih
                def st_10() -> tuple[bool, str, str, str]:
                    entries = db.scalars(select(JournalEntry)).all()
                    unbalanced = 0
                    for entry in entries:
                        d_sum = sum((Decimal(str(ln.debit)) for ln in entry.lines), ZERO)
                        c_sum = sum((Decimal(str(ln.credit)) for ln in entry.lines), ZERO)
                        if d_sum != c_sum or d_sum <= ZERO:
                            unbalanced += 1
                    bs = ledger_svc.get_balance_sheet()
                    inc = ledger_svc.get_income_statement()
                    formula_ok = (inc.total_revenue - inc.total_cogs - inc.total_operating_expense) == inc.net_profit
                    ok = len(entries) >= 10 and unbalanced == 0 and bs.is_balanced and formula_ok
                    return (
                        ok,
                        "0 jurnal timpang, Neraca Seimbang, Laba = Rev - HPP - Beban",
                        f"{len(entries)} jurnal (timpang={unbalanced}), Balanced={bs.is_balanced}, Net={_fmt_rp(inc.net_profit)}",
                        f"Aset {_fmt_rp(bs.total_assets)} == Liabilitas {_fmt_rp(bs.total_liabilities)} + Ekuitas {_fmt_rp(bs.total_equity)} + Laba {_fmt_rp(bs.current_period_net_profit)}.",
                    )

                run_case(
                    "ST-10",
                    "Akuntansi Inti",
                    "Integritas Double-Entry, Neraca Seimbang & Laba Bersih",
                    "Aset = Liabilitas + Ekuitas + Laba; Laba = Pendapatan - HPP - Beban",
                    st_10,
                )

                # ST-11: Keamanan RBAC, Portal Publik Tersanitasi & Sanitasi PII Cloud AI
                def st_11() -> tuple[bool, str, str, str]:
                    t = state["main_ticket"]
                    pub = tickets_svc.get_public_tracking(t.public_qr_token)
                    pub_text = pub.model_dump_json().lower()
                    sanitized = PIISanitizer.sanitize(
                        "Nama: Budi Santoso, HP: 081234567890, Alamat: Jl. Mawar No 5, HPP: Rp 110.000 laptop mati total"
                    )
                    rbac_ok = (
                        not RBACPolicy.can_view_hpp(UserRole.TEKNISI)
                        and RBACPolicy.can_view_hpp(UserRole.ADMIN_KASIR)
                        and RBACPolicy.can_view_net_profit(UserRole.OWNER)
                        and not RBACPolicy.can_view_net_profit(UserRole.MANAGER)
                    )
                    pii_ok = (
                        "budi santoso" not in sanitized.lower()
                        and "081234567890" not in sanitized
                        and "110.000" not in sanitized
                    )
                    pub_ok = (
                        "****" in pub.masked_phone
                        and "technician" not in pub_text
                        and "hpp" not in pub_text
                        and pub.dp_paid_total == Decimal("100000.00")
                    )
                    ok = rbac_ok and pii_ok and pub_ok
                    return (
                        ok,
                        "RBAC terkunci, PII tersanitasi, Portal publik tanpa HPP/teknisi & DP tampil",
                        f"RBAC={rbac_ok}, PII={pii_ok}, Public={pub_ok} (DP={_fmt_rp(pub.dp_paid_total)})",
                        "Perlindungan privasi pelanggan, pembatasan hak akses HPP/Laba-Rugi & sanitasi Gemini AI aktif.",
                    )

                run_case(
                    "ST-11",
                    "Keamanan & AI",
                    "Isolasi RBAC, Portal Publik Tersanitasi & Filter PII Cloud AI",
                    "No HPP/Nama/HP/Nominal keluar ke Teknisi, Publik, atau Gemini API",
                    st_11,
                )

                # ST-12: Pengingat Proaktif 3-Kategori & Timeline Riwayat Status Kronologis
                def st_12() -> tuple[bool, str, str, str]:
                    t_main = state["main_ticket"]
                    hist = tickets_svc.list_status_history(t_main.id)
                    status_seq = [h.to_status.value for h in hist]

                    # Siapkan 3 skenario waktu agar seluruh kategori pengingat muncul
                    now_ref = datetime.now(timezone.utc)
                    # 1. Belum digarap (MASUK)
                    t_wait = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            brand_id=brand_asus.id,
                            device_model="Wait Test",
                            initial_complaint="Belum digarap",
                        ),
                        kasir,
                    )
                    t_wait.created_at = now_ref - timedelta(days=3)
                    # 2. Terlambat (DIKERJAKAN lewat estimated_due_at)
                    t_late = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            brand_id=brand_asus.id,
                            device_model="Late Test",
                            initial_complaint="Lewat tenggat",
                            estimated_duration="2 Hari",
                        ),
                        kasir,
                    )
                    tickets_svc.claim_ticket(t_late.id, teknisi)
                    t_late.estimated_due_at = now_ref - timedelta(days=2)
                    # 3. Belum diambil > 7 hari (SELESAI)
                    t_old = tickets_svc.create_ticket(
                        TicketCreateRequest(
                            customer_id=cust_walkin.id,
                            brand_id=brand_asus.id,
                            device_model="Old Done Test",
                            initial_complaint="Belum diambil lama",
                        ),
                        kasir,
                    )
                    tickets_svc.claim_ticket(t_old.id, teknisi)
                    tickets_svc.update_diagnosis(
                        t_old.id,
                        TicketDiagnosisRequest(
                            diagnosis_damage="BIOS/EC Corrupt",
                            diagnosis_action="Flash BIOS/EC",
                            diagnosis_ic_location="U21",
                        ),
                        teknisi,
                    )
                    tickets_svc.start_running_test(t_old.id, teknisi)
                    tickets_svc.finish_ticket(t_old.id, TicketFinishRequest(is_interrupted=False), teknisi)
                    t_old.completed_at = now_ref - timedelta(days=10)
                    db.flush()

                    rem = ServiceReminderManager(db).get_summary(owner, now=now_ref)
                    ok = (
                        len(hist) >= 6
                        and status_seq[0] == "MASUK"
                        and status_seq[-1] == "LUNAS"
                        and rem.belum_digarap_count >= 1
                        and rem.terlambat_count >= 1
                        and rem.belum_diambil_count >= 1
                    )
                    return (
                        ok,
                        "Timeline >= 6 langkah (MASUK..LUNAS) & 3 kategori pengingat terdeteksi",
                        f"History={len(hist)} ({status_seq[0]}..{status_seq[-1]}), Wait={rem.belum_digarap_count}, Late={rem.terlambat_count}, Old={rem.belum_diambil_count}",
                        "Pengingat 3-kategori & riwayat status kronologis bekerja akurat untuk pemantauan SLA.",
                    )

                run_case(
                    "ST-12",
                    "Pengingat & Timeline",
                    "Pengingat Proaktif 3-Kategori & Riwayat Status Kronologis",
                    "MASUK=Belum Digarap; Aktif > 23:59:59 Tenggat=Terlambat; SELESAI > 7 hari=Belum Diambil",
                    st_12,
                )
        finally:
            engine.dispose()

        passed_count = sum(1 for r in results if r["passed"])
        failed_count = len(results) - passed_count
        total_ms = round((time.perf_counter() - started_all) * 1000, 2)
        return {
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "database_isolated": True,
            "total_tests": len(results),
            "passed": passed_count,
            "failed": failed_count,
            "all_passed": failed_count == 0,
            "total_duration_ms": total_ms,
            "cases": results,
        }
