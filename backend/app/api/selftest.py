"""Router Uji Sistem Internal (Self-Test Suite terisolasi di SQLite in-memory)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import require_roles
from app.core.rbac import SPV_UP
from app.models import User
from app.services.selftest_service import SystemSelfTestRunner

router = APIRouter(prefix="/api/selftest", tags=["Self-Test"])


@router.post("/run")
def run_system_selftest(_: User = Depends(require_roles(*SPV_UP))) -> dict:
    """Jalankan 11 skenario uji fungsi & perhitungan secara terisolasi (0 efek ke DB asli)."""
    return SystemSelfTestRunner().run_all()
