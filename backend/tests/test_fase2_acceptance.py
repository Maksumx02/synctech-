"""Acceptance Test Suite FASE 2 — SynchTech Solution Accounting (Blueprint Final v2.0)."""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUDIT_PRELAUNCH"] = "false"
os.environ["SYNC_SHARED_SECRET"] = "TEST_SYNC_SECRET_123"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.database import Base, create_db_engine, get_db  # noqa: E402
from app.core.security import SecurityManager  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import AuditLog, ChartOfAccount, Customer, Item, JournalEntry, MasterBrand, MasterCategory  # noqa: E402
from seed import DatabaseSeeder  # noqa: E402


@pytest.fixture()
def ctx():
    """Fresh SQLite in-memory database + seeded RBAC accounts + TestClient per test."""
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as seed_db:
        DatabaseSeeder(seed_db, SecurityManager()).run()
        seed_db.commit()

    app = create_app()

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    def login(username: str, password: str) -> dict[str, str]:
        res = client.post("/api/auth/login", json={"username": username, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    headers = {
        "owner": login("owner", "Owner@2026!ChangeMe"),
        "manager": login("manager", "Manager@2026!ChangeMe"),
        "spv": login("spv", "Spv@2026!ChangeMe"),
        "kasir": login("kasir", "Kasir@2026!ChangeMe"),
        "teknisi1": login("teknisi1", "Teknisi1@2026!ChangeMe"),
        "teknisi2": login("teknisi2", "Teknisi2@2026!ChangeMe"),
    }

    with TestingSession() as db:
        refs = {
            "brand_asus_id": str(db.scalar(select(MasterBrand.id).where(MasterBrand.name == "Asus"))),
            "cat_kbd_id": str(db.scalar(select(MasterCategory.id).where(MasterCategory.name == "Keyboard"))),
            "cust_walkin_id": str(db.scalar(select(Customer.id).where(Customer.customer_code == "CUST-WALKIN"))),
            "cust_corp_id": str(db.scalar(select(Customer.id).where(Customer.customer_code == "CUST-CORP-001"))),
            "item_kbd_id": str(db.scalar(select(Item.id).where(Item.sku == "SP-KBD-ASUS-X441-BL-SP"))),
            "item_ssd_id": str(db.scalar(select(Item.id).where(Item.sku == "SP-SSD-UNIV-256-NVME"))),
            "item_timah_id": str(db.scalar(select(Item.id).where(Item.sku == "OP-CON-001"))),
            "acct_6101_id": str(db.scalar(select(ChartOfAccount.id).where(ChartOfAccount.code == "6-101"))),
        }

    yield {
        "client": client,
        "headers": headers,
        "Session": TestingSession,
        "refs": refs,
    }
    engine.dispose()


def _create_ticket(ctx, customer_key: str = "cust_walkin_id") -> dict:
    res = ctx["client"].post(
        "/api/tickets",
        headers=ctx["headers"]["kasir"],
        json={
            "customer_id": ctx["refs"][customer_key],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_model": "X441U",
            "initial_complaint": "Tidak bisa nyala setelah kena air",
            "estimated_service_fee": "150000.00",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_health_and_two_step_qr_pin_auth(ctx):
    c = ctx["client"]
    h = c.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["db_ok"] is True

    # Tahap 1: Scan QR kartu hanya identifikasi (tanpa JWT)
    lookup = c.post("/api/auth/qr-lookup", json={"qr_card_token": "SYNCH-CARD-TEK1-DEV01"})
    assert lookup.status_code == 200
    assert lookup.json()["username"] == "teknisi1"
    assert lookup.json()["requires_pin"] is True
    assert "access_token" not in lookup.json()

    # Tahap 2: PIN salah ditolak 401
    bad_pin = c.post("/api/auth/qr-pin-login", json={"qr_card_token": "SYNCH-CARD-TEK1-DEV01", "pin": "999999"})
    assert bad_pin.status_code == 401

    # Tahap 2: PIN format tidak valid ditolak 422
    fmt_bad = c.post("/api/auth/qr-pin-login", json={"qr_card_token": "SYNCH-CARD-TEK1-DEV01", "pin": "12a"})
    assert fmt_bad.status_code == 422

    # Tahap 2: PIN benar sukses terbitkan JWT
    good = c.post("/api/auth/qr-pin-login", json={"qr_card_token": "SYNCH-CARD-TEK1-DEV01", "pin": "112233"})
    assert good.status_code == 200
    assert "access_token" in good.json()


def test_ac1_ticket_pool_and_self_assign_locking(ctx):
    c = ctx["client"]
    ticket = _create_ticket(ctx)
    assert ticket["status"] == "MASUK"
    assert ticket["technician_id"] is None

    # Muncul di bursa terbuka teknisi
    pool = c.get("/api/tickets/pool", headers=ctx["headers"]["teknisi1"])
    assert pool.status_code == 200
    assert any(t["id"] == ticket["id"] for t in pool.json())

    # Teknisi 1 klaim tiket -> terkunci
    claimed = c.post(f"/api/tickets/{ticket['id']}/claim", headers=ctx["headers"]["teknisi1"])
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "DIKERJAKAN"

    # Teknisi 2 tidak bisa klaim ulang atau mengisi diagnosa tiket Teknisi 1
    reclaim = c.post(f"/api/tickets/{ticket['id']}/claim", headers=ctx["headers"]["teknisi2"])
    assert reclaim.status_code == 409

    hijack = c.post(
        f"/api/tickets/{ticket['id']}/diagnosis",
        headers=ctx["headers"]["teknisi2"],
        json={
            "diagnosis_damage": "Short 19V",
            "diagnosis_action": "Ganti kapasitor",
            "diagnosis_ic_location": "PC801",
        },
    )
    assert hijack.status_code == 403


def test_ac2_sop_gatekeeper_and_interrupted_finish(ctx):
    c = ctx["client"]
    ticket = _create_ticket(ctx)
    tid = ticket["id"]
    c.post(f"/api/tickets/{tid}/claim", headers=ctx["headers"]["teknisi1"])

    # Ditolak masuk RUNNING_TEST jika diagnosa kosong
    blocked = c.post(f"/api/tickets/{tid}/running-test", headers=ctx["headers"]["teknisi1"])
    assert blocked.status_code == 422

    # Interupsi Selesai tanpa alasan wajib ditolak
    bad_int = c.post(
        f"/api/tickets/{tid}/finish",
        headers=ctx["headers"]["teknisi1"],
        json={"is_interrupted": True, "interruption_reason": "   "},
    )
    assert bad_int.status_code == 422

    # Interupsi Selesai dengan alasan wajib sukses & tercatat di Audit Log + Faktur
    reason = "Pelanggan buru-buru mengejar penerbangan"
    ok_int = c.post(
        f"/api/tickets/{tid}/finish",
        headers=ctx["headers"]["teknisi1"],
        json={"is_interrupted": True, "interruption_reason": reason},
    )
    assert ok_int.status_code == 200
    assert ok_int.json()["status"] == "SELESAI"
    assert ok_int.json()["interruption_reason"] == reason

    inv = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=ctx["headers"]["kasir"],
        json={
            "ticket_id": tid,
            "service_fee": "150000.00",
            "payment_splits": [{"payment_method": "CASH", "amount": "150000.00"}],
        },
    )
    assert inv.status_code == 201, inv.text
    assert inv.json()["interruption_reason_snapshot"] == reason

    with ctx["Session"]() as db:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "INTERUPSI_SELESAI"))
        assert audit is not None
        assert audit.reason == reason


def test_ac3_auto_po_qr_proportional_shipping_dp_deduction_and_balanced_ledger(ctx):
    c = ctx["client"]
    ticket = _create_ticket(ctx)
    tid = ticket["id"]
    c.post(f"/api/tickets/{tid}/claim", headers=ctx["headers"]["teknisi1"])
    c.post(
        f"/api/tickets/{tid}/diagnosis",
        headers=ctx["headers"]["teknisi1"],
        json={
            "diagnosis_damage": "Keyboard konslet",
            "diagnosis_action": "Ganti keyboard tanam",
            "diagnosis_ic_location": "KBC1",
        },
    )

    # Parameter terkunci salah ditolak deterministik
    bad_req = c.post(
        f"/api/tickets/{tid}/part-requests",
        headers=ctx["headers"]["teknisi1"],
        json={
            "item_id": ctx["refs"]["item_kbd_id"],
            "category_id": ctx["refs"]["cat_kbd_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "series_spec": "X441 Tanam",
            "locked_params": {"Fitur": "RGB-Ilegal", "Status": "Sudah Pasang"},
            "quantity": 1,
        },
    )
    assert bad_req.status_code == 422

    # Request part valid -> penamaan otomatis baku
    part_req = c.post(
        f"/api/tickets/{tid}/part-requests",
        headers=ctx["headers"]["teknisi1"],
        json={
            "item_id": ctx["refs"]["item_kbd_id"],
            "category_id": ctx["refs"]["cat_kbd_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "series_spec": "X441 Tanam",
            "locked_params": {"Fitur": "+Backlit", "Status": "Sudah Pasang"},
            "quantity": 1,
            "estimated_sell_price": "325000.00",
        },
    )
    assert part_req.status_code == 201, part_req.text
    assert part_req.json()["standardized_part_name"] == "Keyboard Asus X441 Tanam +Backlit (Sudah Pasang)"
    req_id = part_req.json()["id"]

    # Kasir tidak boleh ACC PO (hanya SPV+)
    deny_approve = c.post(
        f"/api/tickets/part-requests/{req_id}/approve",
        headers=ctx["headers"]["kasir"],
        json={"estimated_unit_cost": "185000.00"},
    )
    assert deny_approve.status_code == 403

    # SPV ACC -> otomatis buat Draf PO & QR Barang
    approved = c.post(
        f"/api/tickets/part-requests/{req_id}/approve",
        headers=ctx["headers"]["spv"],
        json={"estimated_unit_cost": "185000.00"},
    )
    assert approved.status_code == 200, approved.text
    po_id = approved.json()["purchase_order_id"]
    qr_code = approved.json()["generated_qr_codes"][0]
    assert qr_code.startswith("PART-")

    # Faktur Beli Sparepart (2 item + ongkir Rp 30.000 proporsional) -> HPP otomatis teralokasi
    pb = c.post(
        "/api/transactions/purchase-invoices",
        headers=ctx["headers"]["kasir"],
        json={
            "invoice_type": "SPAREPART_INVENTORY",
            "purchase_order_id": po_id,
            "payment_method": "BANK_TRANSFER",
            "shipping_cost": "30000.00",
            "items": [
                {"item_id": ctx["refs"]["item_kbd_id"], "quantity": 1, "unit_price": "100000.00"},
                {"item_id": ctx["refs"]["item_ssd_id"], "quantity": 1, "unit_price": "200000.00"},
            ],
        },
    )
    assert pb.status_code == 201, pb.text
    pb_items = pb.json()["items"]
    assert Decimal(pb_items[0]["allocated_shipping"]) == Decimal("10000.00")
    assert Decimal(pb_items[1]["allocated_shipping"]) == Decimal("20000.00")
    assert Decimal(pb_items[0]["effective_unit_hpp"]) == Decimal("110000.00")

    # Faktur Beli Consumable (langsung Beban Operasional, stok tetap 0)
    pb_op = c.post(
        "/api/transactions/purchase-invoices",
        headers=ctx["headers"]["kasir"],
        json={
            "invoice_type": "OPERATIONAL_EXPENSE",
            "payment_method": "CASH",
            "items": [{"item_id": ctx["refs"]["item_timah_id"], "quantity": 2, "unit_price": "25000.00"}],
        },
    )
    assert pb_op.status_code == 201, pb_op.text

    # Teknisi scan QR part ke unit (status -> PERBAIKAN, reserved = 1)
    rsv = c.post(
        f"/api/tickets/{tid}/reserve-part",
        headers=ctx["headers"]["teknisi1"],
        json={"qr_code": qr_code, "unit_sell_price": "325000.00", "warranty_days": 30},
    )
    assert rsv.status_code == 200, rsv.text
    assert "unit_hpp_snapshot" not in rsv.json()  # Isolasi RBAC Teknisi

    # Running test & selesai normal
    assert c.post(f"/api/tickets/{tid}/running-test", headers=ctx["headers"]["teknisi1"]).status_code == 200
    assert c.post(f"/api/tickets/{tid}/finish", headers=ctx["headers"]["teknisi1"], json={"is_interrupted": False}).status_code == 200

    # Kasir terima Nota DP Rp 100.000
    dp = c.post(
        "/api/transactions/down-payments",
        headers=ctx["headers"]["kasir"],
        json={"ticket_id": tid, "amount": "100000.00", "payment_method": "QRIS"},
    )
    assert dp.status_code == 201, dp.text

    # Checkout scan QR Tanda Terima: Jasa 150k + Part 325k = 475k - DP 100k = 375k (Split Tunai 200k + QRIS 175k)
    inv = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=ctx["headers"]["kasir"],
        json={
            "receipt_qr_code": ticket["receipt_qr_code"],
            "service_fee": "150000.00",
            "payment_splits": [
                {"payment_method": "CASH", "amount": "200000.00"},
                {"payment_method": "QRIS", "amount": "175000.00"},
            ],
        },
    )
    assert inv.status_code == 201, inv.text
    data = inv.json()
    assert Decimal(data["grand_total"]) == Decimal("475000.00")
    assert Decimal(data["dp_deducted_amount"]) == Decimal("100000.00")
    assert Decimal(data["net_payable_amount"]) == Decimal("375000.00")
    assert Decimal(data["total_hpp"]) == Decimal("110000.00")
    assert data["warranty_qr_code"].startswith("WAR-")

    # Pastikan SELURUH jurnal yang terbentuk seimbang sempurna (SUM Debit == SUM Kredit)
    with ctx["Session"]() as db:
        entries = db.scalars(select(JournalEntry)).all()
        assert len(entries) >= 4
        for entry in entries:
            sum_d = sum((line.debit for line in entry.lines), Decimal("0.00"))
            sum_c = sum((line.credit for line in entry.lines), Decimal("0.00"))
            assert sum_d == sum_c and sum_d > Decimal("0.00"), f"Unbalanced journal: {entry.journal_number}"

    # Owner cek Neraca & Laba-Rugi seimbang
    bs = c.get("/api/accounting/reports/balance-sheet", headers=ctx["headers"]["owner"])
    assert bs.status_code == 200 and bs.json()["is_balanced"] is True
    inc = c.get("/api/accounting/reports/income-statement", headers=ctx["headers"]["owner"])
    assert inc.status_code == 200
    # Rev 475k - HPP 110k - Consumable 50k = Net Profit 315k
    assert Decimal(inc.json()["net_profit"]) == Decimal("315000.00")


def test_ac4_cancel_unreserve_and_dp_settlement(ctx):
    c = ctx["client"]
    # Tambah stok SSD 2 unit
    c.post(
        "/api/transactions/purchase-invoices",
        headers=ctx["headers"]["kasir"],
        json={
            "invoice_type": "SPAREPART_INVENTORY",
            "payment_method": "CASH",
            "items": [{"item_id": ctx["refs"]["item_ssd_id"], "quantity": 2, "unit_price": "250000.00"}],
        },
    )

    ticket = _create_ticket(ctx)
    tid = ticket["id"]
    c.post(f"/api/tickets/{tid}/claim", headers=ctx["headers"]["teknisi1"])
    rsv = c.post(
        f"/api/tickets/{tid}/reserve-part",
        headers=ctx["headers"]["teknisi1"],
        json={"item_id": ctx["refs"]["item_ssd_id"], "quantity": 1},
    )
    assert rsv.status_code == 200

    # DP Rp 100.000
    dp = c.post(
        "/api/transactions/down-payments",
        headers=ctx["headers"]["kasir"],
        json={"ticket_id": tid, "amount": "100000.00", "payment_method": "CASH"},
    )
    dp_id = dp.json()["id"]

    # Batal servis -> otomatis unreserve part reserved kembali ke gudang
    cancelled = c.post(
        f"/api/tickets/{tid}/cancel",
        headers=ctx["headers"]["kasir"],
        json={"reason": "Biaya perbaikan terlalu tinggi"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["unreserved_part_count"] == 1
    assert Decimal(cancelled.json()["active_dp_total"]) == Decimal("100000.00")

    items = c.get("/api/master/items", headers=ctx["headers"]["kasir"]).json()
    ssd = next(i for i in items if i["id"] == ctx["refs"]["item_ssd_id"])
    assert ssd["stock_on_hand"] == 2 and ssd["stock_reserved"] == 0 and ssd["stock_available"] == 2

    # Penyelesaian DP: Refund 70k + Biaya Cek 30k
    settled = c.post(
        f"/api/transactions/down-payments/{dp_id}/settle-cancel",
        headers=ctx["headers"]["kasir"],
        json={"refund_amount": "70000.00", "check_fee_amount": "30000.00", "refund_method": "CASH"},
    )
    assert settled.status_code == 200
    assert settled.json()["status"] == "PARTIAL_CHECK_FEE"


def test_ac6_rbac_isolation_and_public_tracking_privacy(ctx):
    c = ctx["client"]
    ticket = _create_ticket(ctx)
    tid = ticket["id"]
    c.post(f"/api/tickets/{tid}/claim", headers=ctx["headers"]["teknisi1"])

    # Teknisi tidak boleh melihat HPP di master items
    tek_items = c.get("/api/master/items", headers=ctx["headers"]["teknisi1"]).json()
    assert tek_items and all("hpp_average" not in item for item in tek_items)

    # Teknisi ditolak dari faktur jual, laba-rugi, margin kotor, CoA, audit log
    assert c.post("/api/transactions/sales-invoices/checkout", headers=ctx["headers"]["teknisi1"], json={}).status_code == 403
    assert c.get("/api/accounting/reports/income-statement", headers=ctx["headers"]["teknisi1"]).status_code == 403
    assert c.get("/api/accounting/reports/gross-margin", headers=ctx["headers"]["teknisi1"]).status_code == 403
    assert c.get("/api/accounting/audit-logs", headers=ctx["headers"]["teknisi1"]).status_code == 403

    # Kasir ditolak dari tambah merk/kategori, laba-rugi bersih, & manajemen user
    assert c.post("/api/master/brands", headers=ctx["headers"]["kasir"], json={"name": "Alienware"}).status_code == 403
    assert c.get("/api/accounting/reports/income-statement", headers=ctx["headers"]["kasir"]).status_code == 403
    assert c.get("/api/users", headers=ctx["headers"]["kasir"]).status_code == 403

    # Manager boleh margin kotor tetapi ditolak dari Laba-Rugi bersih & manajemen user
    assert c.get("/api/accounting/reports/gross-margin", headers=ctx["headers"]["manager"]).status_code == 200
    assert c.get("/api/accounting/reports/income-statement", headers=ctx["headers"]["manager"]).status_code == 403
    assert c.get("/api/users", headers=ctx["headers"]["manager"]).status_code == 403

    # Tambah DP agar portal publik menampilkan status DP secara transparan
    dp_res = c.post(
        "/api/transactions/down-payments",
        headers=ctx["headers"]["kasir"],
        json={"ticket_id": tid, "amount": "50000.00", "payment_method": "QRIS"},
    )
    assert dp_res.status_code == 201

    # Portal publik tanpa login: sembunyikan nama teknisi, HPP, & samarkan nomor HP
    pub = c.get(f"/api/public/track/{ticket['public_qr_token']}")
    assert pub.status_code == 200
    pdata = pub.json()
    assert pdata["status_label"] == "Sedang Dicek"
    assert "****" in pdata["masked_phone"]
    assert "technician" not in str(pdata).lower()
    assert "hpp" not in str(pdata).lower()
    assert "accessories_included" in pdata
    assert "estimated_duration" in pdata
    assert Decimal(pdata["dp_paid_total"]) == Decimal("50000.00")
    assert isinstance(pdata["approved_parts"], list)


def test_edge_cases_ar_rma_void_opname_qr_and_sync(ctx):
    c = ctx["client"]

    # 1. Piutang korporat ditolak untuk non-korporat, lolos untuk korporat
    deny_ar = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=ctx["headers"]["kasir"],
        json={
            "customer_id": ctx["refs"]["cust_walkin_id"],
            "service_fee": "100000.00",
            "payment_splits": [{"payment_method": "RECEIVABLE_AR", "amount": "100000.00"}],
        },
    )
    assert deny_ar.status_code == 422

    corp_inv = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=ctx["headers"]["kasir"],
        json={
            "customer_id": ctx["refs"]["cust_corp_id"],
            "service_fee": "200000.00",
            "service_warranty_days": 90,
            "payment_splits": [
                {"payment_method": "CASH", "amount": "50000.00"},
                {"payment_method": "RECEIVABLE_AR", "amount": "150000.00"},
            ],
        },
    )
    assert corp_inv.status_code == 201, corp_inv.text
    assert corp_inv.json()["status"] == "PARTIAL"
    inv_id = corp_inv.json()["id"]

    # 2. Klaim Garansi RMA dari faktur korporat -> biaya jasa Rp 0 dalam masa garansi
    rma = c.post(
        "/api/tickets/rma",
        headers=ctx["headers"]["kasir"],
        json={"parent_sales_invoice_id": inv_id, "complaint": "Layar kembali berkedip"},
    )
    assert rma.status_code == 201, rma.text
    assert rma.json()["ticket_type"] == "GARANSI_RMA"
    assert rma.json()["is_under_warranty"] is True
    assert Decimal(rma.json()["estimated_service_fee"]) == Decimal("0.00")

    # 3. Void Faktur Jual oleh SPV -> reversal entry terbentuk
    void_res = c.post(
        f"/api/transactions/sales-invoices/{inv_id}/void",
        headers=ctx["headers"]["spv"],
        json={"reason": "Kesalahan input nominal pelanggan korporat"},
    )
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "VOIDED"
    assert void_res.json()["void_journal_entry_id"] is not None

    # 4. Stock Opname -> approve Manager
    c.post(
        "/api/transactions/purchase-invoices",
        headers=ctx["headers"]["kasir"],
        json={
            "invoice_type": "SPAREPART_INVENTORY",
            "payment_method": "CASH",
            "items": [{"item_id": ctx["refs"]["item_kbd_id"], "quantity": 3, "unit_price": "150000.00"}],
        },
    )
    op = c.post(
        "/api/transactions/stock-opnames",
        headers=ctx["headers"]["spv"],
        json={"lines": [{"item_id": ctx["refs"]["item_kbd_id"], "physical_qty": 2, "notes": "1 cacat fisik"}]},
    )
    assert op.status_code == 201
    app_op = c.post(f"/api/transactions/stock-opnames/{op.json()['id']}/approve", headers=ctx["headers"]["manager"])
    assert app_op.status_code == 200
    assert app_op.json()["status"] == "APPROVED"

    # 5. Generator QR PNG on-the-fly (BytesIO)
    qr_png = c.get(f"/api/qr/ticket/{rma.json()['id']}/public")
    assert qr_png.status_code == 200
    assert qr_png.headers["content-type"] == "image/png"
    assert qr_png.content.startswith(b"\x89PNG\r\n\x1a\n")

    # 6. Internal Sync endpoints terproteksi X-Sync-Token
    assert c.get("/api/internal/sync/pending").status_code == 401
    sync_hdr = {"X-Sync-Token": "TEST_SYNC_SECRET_123"}
    pending = c.get("/api/internal/sync/pending", headers=sync_hdr)
    assert pending.status_code == 200
    assert len(pending.json()["records"]) > 0
    marked = c.post("/api/internal/sync/mark-synced", headers=sync_hdr, json={"ids": pending.json()["record_ids"]})
    assert marked.status_code == 200 and marked.json()["marked"] > 0
    last_ts = c.get("/api/internal/sync/last-timestamp", headers=sync_hdr)
    assert last_ts.status_code == 200 and last_ts.json()["timestamp"] is not None


def test_qris_dana_account_and_cash_bank_transfer(ctx):
    c = ctx["client"]
    accts = c.get("/api/accounting/cash-bank/accounts", headers=ctx["headers"]["kasir"]).json()
    by_code = {a["code"]: a for a in accts}
    assert "1-103" in by_code and "1-104" in by_code and "1-105" in by_code
    assert by_code["1-104"]["name"] == "QRIS DANA"

    # Penjualan barang/jasa dibayar langsung ke akun QRIS DANA (1-104)
    inv = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=ctx["headers"]["kasir"],
        json={
            "customer_id": ctx["refs"]["cust_walkin_id"],
            "service_fee": "250000.00",
            "payment_splits": [
                {
                    "payment_method": "QRIS",
                    "account_id": by_code["1-104"]["id"],
                    "amount": "250000.00",
                }
            ],
        },
    )
    assert inv.status_code == 201, inv.text

    # Transfer Rp 200.000 dari QRIS DANA -> Rekening Bank Utama (1-102)
    trf = c.post(
        "/api/accounting/cash-bank/transfer",
        headers=ctx["headers"]["manager"],
        json={
            "from_account_id": by_code["1-104"]["id"],
            "to_account_id": by_code["1-102"]["id"],
            "amount": "200000.00",
            "notes": "Pencairan saldo QRIS DANA ke Bank",
        },
    )
    assert trf.status_code == 201, trf.text
    assert trf.json()["reference_type"] == "CASH_TRANSFER"

    bals = {
        b["code"]: Decimal(b["current_balance"])
        for b in c.get("/api/accounting/cash-bank/balances", headers=ctx["headers"]["manager"]).json()
    }
    assert bals["1-104"] == Decimal("50000.00")
    assert bals["1-102"] == Decimal("200000.00")


def test_unified_contact_dual_role_and_tanda_terima_fields(ctx):
    c = ctx["client"]
    hdr = ctx["headers"]["kasir"]

    # 1. Buat kontak merangkap Pelanggan sekaligus Pemasok -> ID auto-generate keduanya tertaut
    dual = c.post(
        "/api/master/contacts",
        headers=hdr,
        json={
            "full_name": "CV Mitra Teknologi",
            "phone": "081233334444",
            "address": "Jl. Sudirman 10",
            "bank_account": "BCA 555666777",
            "is_customer": True,
            "is_supplier": True,
            "is_corporate": True,
            "credit_limit": "5000000.00",
        },
    )
    assert dual.status_code == 201, dual.text
    d = dual.json()
    assert d["is_customer"] is True and d["is_supplier"] is True
    assert d["customer_code"].startswith("CUST-")
    assert d["supplier_code"].startswith("SUP-")

    # Daftar kontak terpadu menampilkan CV Mitra Teknologi tepat 1 kali
    all_contacts = c.get("/api/master/contacts", headers=hdr).json()
    matches = [x for x in all_contacts if x["full_name"] == "CV Mitra Teknologi"]
    assert len(matches) == 1

    # 2. Promosikan pelanggan walk-in agar juga merangkap Pemasok
    walkin = next(x for x in all_contacts if x["customer_code"] == "CUST-WALKIN")
    promoted = c.patch(
        f"/api/master/contacts/{walkin['contact_key']}",
        headers=hdr,
        json={"is_supplier": True, "bank_account": "Mandiri 112233"},
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["is_supplier"] is True and promoted.json()["supplier_code"].startswith("SUP-")

    # 3. Tanda Terima Barang (Servis) menyimpan pengecekan awal & estimasi pengerjaan
    tt = c.post(
        "/api/tickets",
        headers=hdr,
        json={
            "customer_id": d["customer_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_model": "Zenbook 14",
            "serial_number": "SN-ZB-001",
            "accessories_included": "Adaptor ori + tas",
            "initial_complaint": "Tidak bisa charging",
            "physical_condition_notes": "Bodi mulus, port USB-C sedikit longgar, layar normal",
            "estimated_duration": "2-3 Hari Kerja",
            "estimated_service_fee": "250000.00",
        },
    )
    assert tt.status_code == 201, tt.text
    assert tt.json()["estimated_duration"] == "2-3 Hari Kerja"
    assert "USB-C" in tt.json()["physical_condition_notes"]

    # 4. Endpoint render QR/QRIS untuk Desain Faktur
    qr_img = c.get("/api/qr/render", params={"data": "00020101021126SYNCHTECH"}, headers=hdr)
    assert qr_img.status_code == 200
    assert qr_img.headers["content-type"] == "image/png"
    assert qr_img.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_payroll_gaji_honor_uang_makan_and_rbac(ctx):
    c = ctx["client"]
    kasir_hdr = ctx["headers"]["kasir"]
    mgr_hdr = ctx["headers"]["manager"]
    owner_hdr = ctx["headers"]["owner"]

    accts = {a["code"]: a for a in c.get("/api/accounting/cash-bank/accounts", headers=mgr_hdr).json()}
    assert "1-101" in accts and "1-102" in accts

    # Kasir BOLEH catat Uang Makan (6-203)
    makan = c.post(
        "/api/accounting/payroll",
        headers=kasir_hdr,
        json={
            "category": "UANG_MAKAN",
            "recipient_name": "Budi (Magang)",
            "amount": "25000.00",
            "account_id": accts["1-101"]["id"],
            "period_label": "Harian",
            "notes": "Uang makan siang",
        },
    )
    assert makan.status_code == 201, makan.text
    assert makan.json()["category"] == "UANG_MAKAN"
    assert makan.json()["account_code"] == "1-101"

    # Kasir DILARANG catat Gaji atau Honor (403)
    assert (
        c.post(
            "/api/accounting/payroll",
            headers=kasir_hdr,
            json={"category": "GAJI", "recipient_name": "Teknisi Board A", "amount": "3000000.00"},
        ).status_code
        == 403
    )
    assert (
        c.post(
            "/api/accounting/payroll",
            headers=kasir_hdr,
            json={"category": "HONOR", "recipient_name": "Siswa Magang", "amount": "500000.00"},
        ).status_code
        == 403
    )

    # Manager/Owner BOLEH catat Gaji (6-201) & Honor (6-202)
    gaji = c.post(
        "/api/accounting/payroll",
        headers=mgr_hdr,
        json={
            "category": "GAJI",
            "recipient_name": "Teknisi Board A",
            "amount": "3500000.00",
            "account_id": accts["1-102"]["id"],
            "period_label": "Desember 2026",
        },
    )
    assert gaji.status_code == 201, gaji.text

    honor = c.post(
        "/api/accounting/payroll",
        headers=owner_hdr,
        json={
            "category": "HONOR",
            "recipient_name": "Ani (Magang SMK)",
            "amount": "750000.00",
            "account_id": accts["1-101"]["id"],
            "period_label": "Desember 2026",
        },
    )
    assert honor.status_code == 201, honor.text

    # Kasir hanya melihat UANG_MAKAN di riwayat
    kasir_list = c.get("/api/accounting/payroll", headers=kasir_hdr).json()
    assert len(kasir_list) == 1
    assert kasir_list[0]["category"] == "UANG_MAKAN"

    # Owner melihat ketiga transaksi & Laba-Rugi mencatat total beban 4.275.000
    owner_list = c.get("/api/accounting/payroll", headers=owner_hdr).json()
    assert {r["category"] for r in owner_list} == {"GAJI", "HONOR", "UANG_MAKAN"}

    inc = c.get("/api/accounting/reports/income-statement", headers=owner_hdr).json()
    assert Decimal(inc["total_operating_expense"]) == Decimal("4275000.00")
    by_code = {r["account_code"]: Decimal(r["balance"]) for r in inc["breakdown"]}
    assert by_code["6-201"] == Decimal("3500000.00")
    assert by_code["6-202"] == Decimal("750000.00")
    assert by_code["6-203"] == Decimal("25000.00")

    bs = c.get("/api/accounting/reports/balance-sheet", headers=owner_hdr).json()
    assert bs["is_balanced"] is True


def test_next_code_preassigned_ids_and_contact_qris(ctx):
    c = ctx["client"]
    kasir_hdr = ctx["headers"]["kasir"]
    spv_hdr = ctx["headers"]["spv"]

    # 1. Endpoint pratinjau next-code untuk seluruh entitas
    for kind in ("customer", "supplier", "item", "service", "ticket", "sales_invoice", "purchase_invoice", "dp", "user_card"):
        r = c.get("/api/qr/next-code", params={"kind": kind}, headers=kasir_hdr)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["kind"] == kind and len(body["code"]) >= 6

    # 2. Kontak dengan ID pratinjau & qris_payload tersimpan penuh
    next_cust = c.get("/api/qr/next-code", params={"kind": "customer"}, headers=kasir_hdr).json()["code"]
    next_sup = c.get("/api/qr/next-code", params={"kind": "supplier"}, headers=kasir_hdr).json()["code"]
    qris_str = "00020101021126CUSTOMERQRISDEMO"
    created_contact = c.post(
        "/api/master/contacts",
        headers=kasir_hdr,
        json={
            "customer_code": next_cust,
            "supplier_code": next_sup,
            "full_name": "Toko QRIS Mitra",
            "phone": "081277778888",
            "qris_payload": qris_str,
            "is_customer": True,
            "is_supplier": True,
        },
    )
    assert created_contact.status_code == 201, created_contact.text
    cc = created_contact.json()
    assert cc["customer_code"] == next_cust
    assert cc["supplier_code"] == next_sup
    assert cc["qris_payload"] == qris_str

    # 3. Item & Jasa dengan SKU auto-generate saat sku kosong
    cat_res = c.post(
        "/api/master/categories",
        headers=spv_hdr,
        json={"name": "Jasa Cleaning Test", "entity_type": "BARANG_SERVIS", "is_sparepart": False},
    )
    assert cat_res.status_code == 201, cat_res.text
    svc_item = c.post(
        "/api/master/items",
        headers=spv_hdr,
        json={
            "category_id": cat_res.json()["id"],
            "series_spec": "Cleaning & Repaste",
            "unit": "jasa",
            "default_sell_price": "125000.00",
            "default_warranty_days": 30,
        },
    )
    assert svc_item.status_code == 201, svc_item.text
    assert svc_item.json()["sku"].startswith("JSA-")

    # 4. Pre-assigned ticket_number, purchase invoice_number, dan sales invoice_number
    next_tk = c.get("/api/qr/next-code", params={"kind": "ticket"}, headers=kasir_hdr).json()["code"]
    tk = c.post(
        "/api/tickets",
        headers=kasir_hdr,
        json={
            "ticket_number": next_tk,
            "customer_id": cc["customer_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_model": "VivoBook 14",
            "initial_complaint": "Thermal throttling",
        },
    )
    assert tk.status_code == 201, tk.text
    assert tk.json()["ticket_number"] == next_tk

    next_pb = c.get("/api/qr/next-code", params={"kind": "purchase_invoice"}, headers=kasir_hdr).json()["code"]
    pb = c.post(
        "/api/transactions/purchase-invoices",
        headers=kasir_hdr,
        json={
            "invoice_number": next_pb,
            "invoice_type": "SPAREPART_INVENTORY",
            "payment_method": "CASH",
            "items": [{"item_id": ctx["refs"]["item_kbd_id"], "quantity": 1, "unit_price": "150000.00"}],
        },
    )
    assert pb.status_code == 201, pb.text
    assert pb.json()["invoice_number"] == next_pb

    next_inv = c.get("/api/qr/next-code", params={"kind": "sales_invoice"}, headers=kasir_hdr).json()["code"]
    inv = c.post(
        "/api/transactions/sales-invoices/checkout",
        headers=kasir_hdr,
        json={
            "invoice_number": next_inv,
            "ticket_id": tk.json()["id"],
            "service_fee": "125000.00",
            "payment_splits": [{"payment_method": "CASH", "amount": "125000.00"}],
        },
    )
    assert inv.status_code == 201, inv.text
    assert inv.json()["invoice_number"] == next_inv


def test_customer_device_persistent_qr_and_repeat_history(ctx):
    c = ctx["client"]
    kasir_hdr = ctx["headers"]["kasir"]
    tek_hdr = ctx["headers"]["teknisi1"]

    # 1. Tanda terima pertama -> otomatis mendaftarkan CustomerDevice permanen (DEV-...)
    t1 = c.post(
        "/api/tickets",
        headers=kasir_hdr,
        json={
            "customer_id": ctx["refs"]["cust_corp_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_model": "ThinkPad T14 Factory",
            "serial_number": "SN-FCT-999",
            "asset_label": "Line Produksi B #07",
            "initial_complaint": "Kunjungan tahun ke-1: Ganti thermal paste",
        },
    )
    assert t1.status_code == 201, t1.text
    d1 = t1.json()
    assert d1["device_id"] is not None
    assert d1["device_code"].startswith("DEV-")
    assert d1["asset_label"] == "Line Produksi B #07"

    # 2. Kunjungan servis kedua (beberapa tahun kemudian) dengan unit QR yang sama
    t2 = c.post(
        "/api/tickets",
        headers=kasir_hdr,
        json={
            "customer_id": ctx["refs"]["cust_corp_id"],
            "device_id": d1["device_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_model": "ThinkPad T14 Factory",
            "initial_complaint": "Kunjungan tahun ke-4: Port charging longgar",
        },
    )
    assert t2.status_code == 201, t2.text
    assert t2.json()["device_id"] == d1["device_id"]
    assert t2.json()["device_code"] == d1["device_code"]

    # 3. Cek pencarian perangkat via kode QR & riwayat servis lengkap (aman untuk Teknisi)
    search_res = c.get("/api/master/devices", params={"q": d1["device_code"]}, headers=tek_hdr)
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["ticket_count"] == 2

    hist = c.get(f"/api/master/devices/{d1['device_id']}/history", headers=tek_hdr)
    assert hist.status_code == 200, hist.text
    body = hist.json()
    assert body["device"]["ticket_count"] == 2
    assert len(body["tickets"]) == 2
    assert "hpp_average" not in str(body)
    complaints = [t["initial_complaint"] for t in body["tickets"]]
    assert any("tahun ke-1" in m for m in complaints)
    assert any("tahun ke-4" in m for m in complaints)


def test_device_types_indent_part_and_unit_arrived(ctx):
    c = ctx["client"]
    kasir_hdr = ctx["headers"]["kasir"]
    spv_hdr = ctx["headers"]["spv"]
    tek_hdr = ctx["headers"]["teknisi1"]

    # 1. Master Jenis Perangkat (4 default + SPV+ tambah baru, Kasir 403)
    dts = c.get("/api/master/device-types", headers=kasir_hdr).json()
    assert {d["name"] for d in dts} >= {"Laptop", "CPU", "Printer", "Proyektor"}
    assert c.post("/api/master/device-types", headers=kasir_hdr, json={"name": "Monitor"}).status_code == 403
    new_dt = c.post("/api/master/device-types", headers=spv_hdr, json={"name": "Monitor"})
    assert new_dt.status_code == 201, new_dt.text
    printer_dt = next(d for d in dts if d["name"] == "Printer")

    # 2. Tanda terima Indent Part (Unit Tidak Ditinggal) -> status MENUNGGU_PART, tidak masuk bursa teknisi, auto-PR CUSTOMER_CONFIRMED
    indent_tk = c.post(
        "/api/tickets",
        headers=kasir_hdr,
        json={
            "customer_id": ctx["refs"]["cust_walkin_id"],
            "brand_id": ctx["refs"]["brand_asus_id"],
            "device_type_id": printer_dt["id"],
            "device_model": "Canon G2010",
            "initial_complaint": "Printhead error, unit dibawa pulang dulu",
            "unit_left_at_shop": False,
            "indent_part_name": "Printhead Canon G2010 Black",
            "estimated_part_cost": "450000.00",
        },
    )
    assert indent_tk.status_code == 201, indent_tk.text
    tk_data = indent_tk.json()
    assert tk_data["status"] == "MENUNGGU_PART"
    assert tk_data["unit_left_at_shop"] is False
    assert tk_data["device_type_name"] == "Printer"

    # Tidak ada di antrean kerja teknisi saat unit belum tiba
    pool_ids = [t["id"] for t in c.get("/api/tickets/pool", headers=tek_hdr).json()]
    assert tk_data["id"] not in pool_ids

    # Otomatis masuk antrean Permintaan Part PO sebagai CUSTOMER_CONFIRMED
    prs = c.get("/api/tickets/part-requests", params={"status": "CUSTOMER_CONFIRMED"}, headers=kasir_hdr).json()
    assert any(p["ticket_id"] == tk_data["id"] and "Printhead Canon G2010" in p["standardized_part_name"] for p in prs)

    # 3. Saat part datang & unit dibawa pelanggan -> mark unit-arrived -> masuk bursa teknisi
    arrived = c.post(f"/api/tickets/{tk_data['id']}/unit-arrived", headers=kasir_hdr)
    assert arrived.status_code == 200, arrived.text
    assert arrived.json()["status"] == "MASUK"
    assert arrived.json()["unit_left_at_shop"] is True
    pool_ids_after = [t["id"] for t in c.get("/api/tickets/pool", headers=tek_hdr).json()]
    assert tk_data["id"] in pool_ids_after


def test_inapp_selftest_runner_passes_all_and_isolates_db(ctx):
    c = ctx["client"]
    before_tickets = len(c.get("/api/tickets", headers=ctx["headers"]["owner"]).json())

    # Teknisi tidak boleh menjalankan self-test (SPV+)
    assert c.post("/api/selftest/run", headers=ctx["headers"]["teknisi1"]).status_code == 403

    res = c.post("/api/selftest/run", headers=ctx["headers"]["owner"])
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["database_isolated"] is True
    assert data["total_tests"] == 12
    assert data["failed"] == 0, f"Failed cases: {[x for x in data['cases'] if not x['passed']]}"
    assert data["all_passed"] is True

    # Pastikan DB utama tidak berubah sama sekali
    after_tickets = len(c.get("/api/tickets", headers=ctx["headers"]["owner"]).json())
    assert after_tickets == before_tickets


def test_audit_switch_role_gated_by_env(ctx, monkeypatch):
    from app.core.config import settings

    c = ctx["client"]
    # Mode produksi (AUDIT_PRELAUNCH=false) wajib menolak switch role
    monkeypatch.setattr(settings, "AUDIT_PRELAUNCH", False)
    denied = c.post(
        "/api/auth/audit-switch-role",
        headers=ctx["headers"]["owner"],
        json={"role": "TEKNISI"},
    )
    assert denied.status_code == 403

    # Mode audit (AUDIT_PRELAUNCH=true) menerbitkan token riil sesuai role tujuan
    monkeypatch.setattr(settings, "AUDIT_PRELAUNCH", True)
    sw_tek = c.post(
        "/api/auth/audit-switch-role",
        headers=ctx["headers"]["owner"],
        json={"role": "TEKNISI"},
    )
    assert sw_tek.status_code == 200, sw_tek.text
    assert sw_tek.json()["user"]["role"] == "TEKNISI"
    tek_hdr = {"Authorization": f"Bearer {sw_tek.json()['access_token']}"}
    # Token TEKNISI hasil switch tetap tidak boleh akses laporan Laba-Rugi
    assert c.get("/api/accounting/reports/income-statement", headers=tek_hdr).status_code == 403

    sw_kasir = c.post(
        "/api/auth/audit-switch-role",
        headers=tek_hdr,
        json={"role": "ADMIN_KASIR"},
    )
    assert sw_kasir.status_code == 200, sw_kasir.text
    assert sw_kasir.json()["user"]["role"] == "ADMIN_KASIR"
