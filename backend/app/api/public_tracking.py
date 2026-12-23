"""Router Portal Pelanggan Publik (/api/public/track/{token}) — tanpa login & tersanitasi."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.tickets import PublicTrackingResponse
from app.services.ticket_service import ServiceTicketManager

router = APIRouter(prefix="/api/public", tags=["Public QR Tracking"])


@router.get("/track/{public_qr_token}", response_model=PublicTrackingResponse)
def track_ticket_public(
    public_qr_token: str,
    db: Session = Depends(get_db),
) -> PublicTrackingResponse:
    """Mengembalikan status tiket tanpa nama teknisi, tanpa HPP, & nomor HP tersamarkan."""
    return ServiceTicketManager(db).get_public_tracking(public_qr_token)
