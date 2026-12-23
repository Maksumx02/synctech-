"""Test modular untuk Pengingat Servis 3-Kategori, Tenggat Estimasi, & Timeline Riwayat Status."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUDIT_PRELAUNCH"] = "false"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.database import Base, create_db_engine, get_db  # noqa: E402
from app.core.security import SecurityManager  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Customer, MasterBrand, ServiceTicket  # noqa: E402
from app.services.ticket_service import parse_duration_to_due_at  # noqa: E402
from seed import DatabaseSeeder  # noqa: E402


def test_parse_duration_to_due_at_end_of_day():
    base = datetime(2026, 12, 23, 10, 15, 0, tzinfo=timezone.utc)
    due_days = parse_duration_to_due_at("3 Hari", base)
    assert due_days == datetime(2026, 12, 26, 23, 59, 59, tzinfo=timezone.utc)

    due_weeks = parse_duration_to_due_at("2 Minggu", base)
    assert due_weeks == datetime(2027, 1, 6, 23, 59, 59, tzinfo=timezone.utc)

    due_hours = parse_duration_to_due_at("4 Jam", base)
    assert due_hours == datetime(2026, 12, 23, 14, 15, 0, tzinfo=timezone.utc)

    assert parse_duration_to_due_at("", base) is None
    assert parse_duration_to_due_at("secepatnya", base) is None


def test_status_history_and_3_category_reminders():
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

    def login(u: str, p: str) -> dict[str, str]:
        r = client.post("/api/auth/login", json={"username": u, "password": p})
        assert r.status_code == 200
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    kasir = login("kasir", "Kasir@2026!ChangeMe")
    tek1 = login("teknisi1", "Teknisi1@2026!ChangeMe")

    with TestingSession() as db:
        cust_id = str(db.scalar(select(Customer.id).where(Customer.customer_code == "CUST-WALKIN")))
        brand_id = str(db.scalar(select(MasterBrand.id).where(MasterBrand.name == "Asus")))

    # Tiket 1: Masih MASUK -> BELUM_DIGARAP
    t1 = client.post(
        "/api/tickets",
        headers=kasir,
        json={
            "customer_id": cust_id,
            "brand_id": brand_id,
            "device_model": "A1404",
            "initial_complaint": "Tidak mau charge",
            "estimated_duration": "3 Hari",
        },
    ).json()
    assert t1["estimated_due_at"] is not None

    # Tiket 2: Sedang dikerjakan & melewati tenggat -> TERLAMBAT
    t2 = client.post(
        "/api/tickets",
        headers=kasir,
        json={
            "customer_id": cust_id,
            "brand_id": brand_id,
            "device_model": "X441U",
            "initial_complaint": "Mati total",
            "estimated_duration": "1 Hari",
        },
    ).json()
    client.post(f"/api/tickets/{t2['id']}/claim", headers=tek1)
    client.post(
        f"/api/tickets/{t2['id']}/diagnosis",
        headers=tek1,
        json={
            "diagnosis_damage": "Short 19V",
            "diagnosis_action": "Ganti IC",
            "diagnosis_ic_location": "PU401",
        },
    )

    # Tiket 3: Selesai & sudah lewat 10 hari -> BELUM_DIAMBIL
    t3 = client.post(
        "/api/tickets",
        headers=kasir,
        json={
            "customer_id": cust_id,
            "brand_id": brand_id,
            "device_model": "TUF F15",
            "initial_complaint": "BIOS corrupt",
        },
    ).json()
    client.post(f"/api/tickets/{t3['id']}/claim", headers=tek1)
    client.post(
        f"/api/tickets/{t3['id']}/diagnosis",
        headers=tek1,
        json={
            "diagnosis_damage": "BIOS/EC Corrupt",
            "diagnosis_action": "Flash BIOS/EC",
            "diagnosis_ic_location": "U21",
        },
    )
    client.post(f"/api/tickets/{t3['id']}/running-test", headers=tek1)
    client.post(f"/api/tickets/{t3['id']}/finish", headers=tek1, json={"is_interrupted": False})

    now = datetime.now(timezone.utc)
    with TestingSession() as db:
        row2 = db.scalar(select(ServiceTicket).where(ServiceTicket.ticket_number == t2["ticket_number"]))
        row3 = db.scalar(select(ServiceTicket).where(ServiceTicket.ticket_number == t3["ticket_number"]))
        row2.estimated_due_at = now - timedelta(days=2)
        row3.completed_at = now - timedelta(days=9)
        db.commit()

    # Cek API history internal & portal publik
    hist3 = client.get(f"/api/tickets/{t3['id']}/history", headers=kasir)
    assert hist3.status_code == 200
    seq = [h["to_status"] for h in hist3.json()]
    assert seq == ["MASUK", "DIKERJAKAN", "DIAGNOSA", "RUNNING_TEST", "SELESAI"]

    pub3 = client.get(f"/api/public/track/{t3['public_qr_token']}").json()
    assert len(pub3["status_history"]) == 5
    assert "changed_by_name" not in str(pub3["status_history"]).lower()

    # Cek API reminders untuk Kasir (semua 3 kategori)
    rem_k = client.get("/api/tickets/reminders", headers=kasir)
    assert rem_k.status_code == 200
    data_k = rem_k.json()
    assert data_k["belum_digarap_count"] == 1
    assert data_k["terlambat_count"] == 1
    assert data_k["belum_diambil_count"] == 1
    assert data_k["total"] == 3
    # Urutan prioritas: TERLAMBAT dulu
    assert data_k["items"][0]["kind"] == "TERLAMBAT"

    # Cek isolasi privasi Teknisi (tidak melihat BELUM_DIAMBIL & no HP disembunyikan)
    rem_t = client.get("/api/tickets/reminders", headers=tek1).json()
    assert rem_t["belum_diambil_count"] == 0
    assert rem_t["total"] == 2
    assert all(i["customer_phone"] is None for i in rem_t["items"])
    engine.dispose()
