"""Router Dual-AI Hybrid: Ollama Lokal (Owner) & Google Gemini tersanitasi (Teknisi/Kasir)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.rbac import KASIR_UP, OWNER_ONLY, TEKNISI_OR_SPV_UP
from app.models import User
from app.schemas.ai import (
    AIStatusResponse,
    CloudAIResponse,
    CustomerTranslateRequest,
    DiagnosisAssistRequest,
    OwnerFinanceQueryRequest,
    OwnerFinanceQueryResponse,
)
from app.services.ai_service import DualAIService

router = APIRouter(prefix="/api/ai", tags=["Dual-AI Hybrid"])


@router.get("/status", response_model=AIStatusResponse)
def ai_status(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AIStatusResponse:
    return DualAIService(db).get_status()


@router.post("/owner/finance-query", response_model=OwnerFinanceQueryResponse)
def owner_finance_query(
    payload: OwnerFinanceQueryRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OWNER_ONLY)),
) -> OwnerFinanceQueryResponse:
    """Konsol AI Keuangan eksklusif Owner (Ollama Qwen 2.5 3B lokal di Node 1)."""
    return DualAIService(db).query_owner_finance(payload.question)


@router.post("/diagnosis-assist", response_model=CloudAIResponse)
def diagnosis_assist(
    payload: DiagnosisAssistRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*TEKNISI_OR_SPV_UP)),
) -> CloudAIResponse:
    """Asisten Diagnosa Motherboard via Gemini tersanitasi + caching lokal."""
    res = DualAIService(db).assist_diagnosis(
        brand=payload.brand,
        device_model=payload.device_model,
        symptoms=payload.symptoms,
        ic_code=payload.ic_code,
    )
    db.commit()
    return res


@router.post("/translate-customer", response_model=CloudAIResponse)
def translate_customer(
    payload: CustomerTranslateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*KASIR_UP)),
) -> CloudAIResponse:
    """Penerjemah catatan teknis ke bahasa pelanggan awam via Gemini tersanitasi + cache."""
    res = DualAIService(db).translate_for_customer(
        technical_notes=payload.technical_notes,
        ticket_status_label=payload.ticket_status_label,
    )
    db.commit()
    return res
