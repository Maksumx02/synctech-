"""Suite Uji FASE 4 — Dual-AI Tersanitasi & Cache, Telegram RBAC, Scheduler & Failover Sync 2-Arah."""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUDIT_PRELAUNCH"] = "false"
os.environ["SYNC_SHARED_SECRET"] = "TEST_SYNC_SECRET_F4"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base, create_db_engine, get_db  # noqa: E402
from app.core.security import SecurityManager  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    DailyClosingLog,
    MasterBrand,
    NodeOrigin,
    RecurringExpenseSchedule,
    ServiceTicket,
    SyncStatus,
    User,
    UserRole,
)
from app.services.ai_service import DualAIService, PIISanitizer  # noqa: E402
from app.services.scheduler_service import SchedulerService  # noqa: E402
from app.services.telegram_service import TelegramService  # noqa: E402
from sync_worker import HybridSyncManager  # noqa: E402
from seed import DatabaseSeeder  # noqa: E402


def _make_node_app(seed: bool = True):
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)
    if seed:
        with Session() as db:
            DatabaseSeeder(db, SecurityManager()).run()
            db.commit()

    app = create_app()

    def _override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return engine, Session, app


def test_pii_sanitizer_strips_sensitive_fields():
    raw = (
        "Nama: Budi Santoso, HP 0812-3456-7890, Alamat: Jl. Merdeka No. 12 Bandung, "
        "Email budi@example.com, HPP Rp 185.000, estimasi Rp 350.000, "
        "gejala short jalur 19V pada PU401."
    )
    cleaned = PIISanitizer.sanitize(raw)
    assert "Budi Santoso" not in cleaned
    assert "0812-3456-7890" not in cleaned
    assert "Merdeka" not in cleaned
    assert "budi@example.com" not in cleaned
    assert "185.000" not in cleaned
    assert "350.000" not in cleaned
    assert "short jalur 19V pada PU401" in cleaned


def test_gemini_sanitization_and_local_cache(monkeypatch):
    engine, Session, _ = _make_node_app()
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"url": str(request.url), "body": request.content.decode("utf-8")})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "Periksa mosfet high-side PQ301 & jalur B+."}]}}
                ]
            },
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "DUMMY_KEY_TEST")
    mock_client = httpx.Client(transport=httpx.MockTransport(handler))

    with Session() as db:
        svc = DualAIService(db, http_client=mock_client)
        r1 = svc.assist_diagnosis(
            brand="Asus",
            device_model="X441U",
            symptoms="Nama: Andi, HP 081299887766, HPP Rp 150.000, mati total short 19V",
            ic_code="PU401",
        )
        db.commit()
        assert r1.cached is False
        assert len(calls) == 1
        assert "Andi" not in calls[0]["body"]
        assert "081299887766" not in calls[0]["body"]
        assert "150.000" not in calls[0]["body"]

        # Panggilan kedua dengan prompt tersanitasi identik -> hit cache lokal (0 HTTP call baru)
        r2 = svc.assist_diagnosis(
            brand="Asus",
            device_model="X441U",
            symptoms="Nama: Andi, HP 081299887766, HPP Rp 150.000, mati total short 19V",
            ic_code="PU401",
        )
        db.commit()
        assert r2.cached is True
        assert r2.hit_count == 1
        assert len(calls) == 1

    engine.dispose()


def test_ai_router_rbac_and_ollama_standby_fallback():
    engine, Session, app = _make_node_app()
    client = TestClient(app)

    tek_tok = client.post("/api/auth/login", json={"username": "teknisi1", "password": "Teknisi1@2026!ChangeMe"}).json()["access_token"]
    owner_tok = client.post("/api/auth/login", json={"username": "owner", "password": "Owner@2026!ChangeMe"}).json()["access_token"]

    # Teknisi dilarang mengakses Konsol AI Keuangan Owner
    assert client.post(
        "/api/ai/owner/finance-query",
        headers={"Authorization": f"Bearer {tek_tok}"},
        json={"question": "Berapa laba bersih?"},
    ).status_code == 403

    # Owner saat Ollama offline otomatis mendapat status STANDBY + metrik deterministik
    res = client.post(
        "/api/ai/owner/finance-query",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"question": "Ringkasan keuangan saat ini?"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "STANDBY"
    assert "metrics_snapshot" in res.json()

    engine.dispose()


def test_telegram_rbac_broadcast_and_scheduler_idempotent(monkeypatch):
    engine, Session, _ = _make_node_app()
    sent_messages: list[str] = []

    def tg_handler(request: httpx.Request) -> httpx.Response:
        sent_messages.append(request.content.decode("utf-8"))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "TEST_TG_TOKEN")
    monkeypatch.setattr(settings, "TELEGRAM_OWNER_CHAT_ID", "9999")
    mock_client = httpx.Client(transport=httpx.MockTransport(tg_handler))

    with Session() as db:
        tek = db.scalar(select(User).where(User.username == "teknisi1"))
        owner = db.scalar(select(User).where(User.username == "owner"))
        assert tek and owner
        tek.telegram_chat_id = "1001"
        owner.telegram_chat_id = "9999"
        db.commit()

        tg = TelegramService(db, http_client=mock_client)
        # Unauthorized chat_id ditolak
        assert "Akses ditolak" in tg.handle_command("7777", "/bursa")
        # Teknisi boleh /bursa tetapi dilarang /laporan & /tanya
        assert "Bursa" in tg.handle_command("1001", "/bursa")
        assert "Akses ditolak" in tg.handle_command("1001", "/laporan")
        assert "Akses ditolak" in tg.handle_command("1001", "/tanya omzet?")
        # Owner boleh /laporan
        assert "Laba Bersih" in tg.handle_command("9999", "/laporan")

        # Scheduler Tutup Buku idempoten
        sched = SchedulerService(db, telegram=tg)
        log1 = sched.run_daily_closing_job(closing_date=date(2026, 12, 22))
        log2 = sched.run_daily_closing_job(closing_date=date(2026, 12, 22))
        assert log1.id == log2.id
        db.commit()
        assert len(sent_messages) >= 1

        # Scheduler pengingat H-3
        sched_row = db.scalar(select(RecurringExpenseSchedule).where(RecurringExpenseSchedule.due_day_of_month == 20))
        assert sched_row is not None
        due_names = sched.run_recurring_expense_reminder_job(today=date(2026, 12, 18))
        assert sched_row.name in due_names

    engine.dispose()


def test_ac5_hybrid_failover_two_way_sync():
    """Simulasi Failover: data offline di Mini Gateway tersinkron ke PC Utama & delta PC ke GW."""
    pc_engine, PcSession, pc_app = _make_node_app(seed=True)
    gw_engine, GwSession, gw_app = _make_node_app(seed=False)

    # Samakan data master awal dari PC -> GW melalui endpoint delta
    pc_transport = httpx.ASGITransport(app=pc_app)
    gw_transport = httpx.ASGITransport(app=gw_app)

    async def run_scenario():
        async def route_handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "pc.local":
                return await pc_transport.handle_async_request(request)
            return await gw_transport.handle_async_request(request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(route_handler)) as client:
            sync_mgr = HybridSyncManager(
                pc_api_url="http://pc.local:8000",
                gw_api_url="http://gw.local:8000",
                sync_secret=settings.SYNC_SHARED_SECRET,
            )
            assert await sync_mgr.cek_kesehatan_pc_utama(client) is True

            # 1. Initial pull: PC -> GW
            pull_stats = await sync_mgr.sinkronisasi_dua_arah(client)
            assert pull_stats["pulled"] > 0

            # 2. Simulasi PC mati: perubahan dibuat langsung di GW (PENDING)
            with GwSession() as gw_db:
                owner_gw = gw_db.scalar(select(User).where(User.username == "owner"))
                gw_brand = MasterBrand(
                    name="Framework-GW",
                    is_active=True,
                    created_by_id=owner_gw.id,
                    node_origin=NodeOrigin.GW,
                    sync_status=SyncStatus.PENDING,
                )
                gw_db.add(gw_brand)
                gw_db.commit()
                gw_brand_id = gw_brand.id

            # 3. PC hidup kembali -> sinkronisasi 2-arah push GW -> PC & mark-synced
            sync_stats = await sync_mgr.sinkronisasi_dua_arah(client)
            assert sync_stats["pushed"] >= 1
            assert sync_stats["marked"] >= 1

            # Pastikan merk buatan GW kini ada di PC Utama & berstatus SYNCED di GW
            with PcSession() as pc_db:
                synced_on_pc = pc_db.get(MasterBrand, gw_brand_id)
                assert synced_on_pc is not None
                assert synced_on_pc.name == "Framework-GW"
                assert synced_on_pc.node_origin == NodeOrigin.GW

            with GwSession() as gw_db:
                on_gw = gw_db.get(MasterBrand, gw_brand_id)
                assert on_gw is not None and on_gw.sync_status == SyncStatus.SYNCED

            # 4. Sinkronisasi ulang harus idempoten (tidak menggandakan data)
            repeat = await sync_mgr.sinkronisasi_dua_arah(client)
            assert repeat["pushed"] == 0

    asyncio.run(run_scenario())
    pc_engine.dispose()
    gw_engine.dispose()
