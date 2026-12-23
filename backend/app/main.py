"""Entrypoint FastAPI — SynchTech Solution Accounting (Modular Monolith v2.0)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import (
    accounting,
    ai,
    auth,
    internal_sync,
    master_data,
    public_tracking,
    qr,
    selftest,
    tickets,
    transactions,
    users,
)
from app.core.config import settings
from app.core.database import engine, ensure_sqlite_schema_upgrades, get_db
from app.services.exceptions import ServiceError


def create_app() -> FastAPI:
    ensure_sqlite_schema_upgrades(engine)
    app = FastAPI(
        title=settings.APP_NAME,
        version="2.0.0",
        description="Sistem Akuntansi Double-Entry & Operasional Servis Laptop Terintegrasi (Active-Standby).",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ServiceError)
    async def _service_error_handler(_request: Request, exc: ServiceError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/api/health", tags=["Health"])
    def health_check(db: Session = Depends(get_db)) -> dict:
        db_ok = True
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        status_text = "ok" if db_ok else "degraded"
        return {
            "status": status_text,
            "app": settings.APP_NAME,
            "version": "2.0.0",
            "node_origin": settings.NODE_ORIGIN,
            "audit_prelaunch": settings.AUDIT_PRELAUNCH,
            "db_ok": db_ok,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # Registrasi seluruh router domain
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(master_data.router)
    app.include_router(tickets.router)
    app.include_router(public_tracking.router)
    app.include_router(qr.router)
    app.include_router(transactions.router)
    app.include_router(accounting.router)
    app.include_router(ai.router)
    app.include_router(selftest.router)
    app.include_router(internal_sync.router)

    # Sajikan React SPA hasil compile (frontend/dist) bila tersedia untuk dev/demo tunggal.
    # Di produksi (Mini Gateway), Caddy melayani frontend/dist secara langsung.
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    index_html = frontend_dist / "index.html"
    if index_html.is_file():
        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Endpoint API tidak ditemukan."})
            if full_path:
                candidate = (frontend_dist / full_path).resolve()
                if candidate.is_file() and frontend_dist.resolve() in candidate.parents:
                    return FileResponse(candidate)
            return FileResponse(index_html)

    return app


app = create_app()
