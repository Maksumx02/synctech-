"""Domain exceptions terstruktur untuk layer Services -> FastAPI exception handlers."""

from __future__ import annotations


class ServiceError(Exception):
    """Base error untuk seluruh layanan bisnis SynchTech."""

    status_code: int = 400

    def __init__(self, detail: str, *, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class DomainError(ServiceError):
    """Pelanggaran aturan bisnis / SOP deterministik (HTTP 422)."""

    status_code = 422


class NotFoundError(ServiceError):
    """Resource tidak ditemukan (HTTP 404)."""

    status_code = 404


class ForbiddenError(ServiceError):
    """Pelanggaran otorisasi RBAC atau kepemilikan tiket (HTTP 403)."""

    status_code = 403


class ConflictError(ServiceError):
    """Duplikasi data / konflik state transaksi (HTTP 409)."""

    status_code = 409
