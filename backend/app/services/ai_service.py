"""Dual-AI Hybrid Service: PIISanitizer, Local Response Cache, Ollama Lokal & Gemini Cloud."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AIProvider, AIResponseCache
from app.schemas.ai import (
    AIStatusResponse,
    CloudAIResponse,
    OwnerFinanceQueryResponse,
)
from app.services.accounting_service import AccountingLedgerService


class PIISanitizer:
    """Filter sanitasi wajib sebelum prompt dikirim ke API Cloud Google Gemini (Blueprint Sec 6.1).

    Menghapus: nama, nomor HP, alamat, email, HPP, dan nominal uang.
    """

    _LABELED_NAME_RE = re.compile(
        r"(?i)\b(nama(?:\s+pelanggan|\s+customer|\s+user|\s+teknisi)?|pelanggan|customer|a/n)\s*[:=]\s*[^\n,;]+"
    )
    _LABELED_ADDRESS_RE = re.compile(
        r"(?i)\b(alamat|address|jl\.|jalan|rt\s*\d+|rw\s*\d+)\s*[:=]?\s*[^\n,;]+"
    )
    _LABELED_HPP_RE = re.compile(
        r"(?i)\b(hpp|harga\s+modal|harga\s+beli|modal|margin\s+kotor|laba\s+bersih|omzet)\s*[:=]?\s*(?:rp\.?\s*)?[\d.,]+\s*(?:rb|ribu|jt|juta|k)?"
    )
    _EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    _PHONE_RE = re.compile(r"(?:\+?62|0)[\s\-]?8(?:[\d][\s\-]?){7,12}\d")
    _CURRENCY_RE = re.compile(
        r"(?i)(?:rp\.?|idr)\s*[\d.,]+(?:\s*(?:rb|ribu|jt|juta|k))?\b|\b\d{1,3}(?:[.,]\d{3})+\s*(?:rupiah)?\b|\b\d+(?:[.,]\d+)?\s*(?:rb|ribu|jt|juta)\b"
    )
    _MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")

    @classmethod
    def sanitize(cls, text: str, *, extra_redactions: list[str] | None = None) -> str:
        result = text or ""
        if extra_redactions:
            for item in extra_redactions:
                cleaned = item.strip()
                if len(cleaned) >= 3:
                    result = re.sub(re.escape(cleaned), "[DIHAPUS]", result, flags=re.I)

        result = cls._LABELED_NAME_RE.sub(lambda m: f"{m.group(1)}: [NAMA_DIHAPUS]", result)
        result = cls._LABELED_ADDRESS_RE.sub("[ALAMAT_DIHAPUS]", result)
        result = cls._LABELED_HPP_RE.sub("[DATA_KEUANGAN_DIHAPUS]", result)
        result = cls._EMAIL_RE.sub("[EMAIL_DIHAPUS]", result)
        result = cls._PHONE_RE.sub("[NO_HP_DIHAPUS]", result)
        result = cls._CURRENCY_RE.sub("[NOMINAL_DIHAPUS]", result)
        result = cls._MULTI_SPACE_RE.sub(" ", result).strip()
        return result


class DualAIService:
    """Mengelola Ollama Lokal (Node 1) & Gemini Cloud tersanitasi dengan caching lokal."""

    def __init__(
        self,
        db: Session,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.db = db
        self._client = http_client

    def _hash_prompt(self, provider: AIProvider, task_type: str, sanitized_prompt: str) -> str:
        raw = f"{provider.value}:{task_type}:{sanitized_prompt}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _get_cache(self, prompt_hash: str) -> AIResponseCache | None:
        entry = self.db.scalar(
            select(AIResponseCache).where(AIResponseCache.prompt_hash == prompt_hash)
        )
        if entry is None:
            return None
        if entry.expires_at is not None:
            exp = entry.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < datetime.now(timezone.utc):
                return None
        entry.hit_count += 1
        self.db.flush()
        return entry

    def _save_cache(
        self,
        *,
        prompt_hash: str,
        provider: AIProvider,
        task_type: str,
        sanitized_prompt: str,
        response_text: str,
        ttl_hours: int = 168,
    ) -> AIResponseCache:
        existing = self.db.scalar(
            select(AIResponseCache).where(AIResponseCache.prompt_hash == prompt_hash)
        )
        expires = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
        if existing is not None:
            existing.response_text = response_text
            existing.expires_at = expires
            existing.hit_count += 1
            self.db.flush()
            return existing
        entry = AIResponseCache(
            prompt_hash=prompt_hash,
            ai_provider=provider,
            task_type=task_type,
            sanitized_prompt=sanitized_prompt,
            response_text=response_text,
            hit_count=0,
            expires_at=expires,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def _post_json(self, url: str, payload: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
        if self._client is not None:
            res = self._client.post(url, json=payload, timeout=timeout)
            res.raise_for_status()
            return res.json()
        with httpx.Client(timeout=timeout) as client:
            res = client.post(url, json=payload)
            res.raise_for_status()
            return res.json()

    def _get_status_code(self, url: str, timeout: float = 2.5) -> int:
        if self._client is not None:
            res = self._client.get(url, timeout=timeout)
            return res.status_code
        with httpx.Client(timeout=timeout) as client:
            res = client.get(url)
            return res.status_code

    def is_ollama_online(self) -> bool:
        try:
            url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"
            return self._get_status_code(url, timeout=2.0) == 200
        except Exception:
            return False

    def get_status(self) -> AIStatusResponse:
        online = self.is_ollama_online()
        return AIStatusResponse(
            ollama_status="ONLINE" if online else "STANDBY",
            ollama_model=settings.OLLAMA_MODEL,
            gemini_configured=bool(settings.GEMINI_API_KEY.strip()),
            gemini_model=settings.GEMINI_MODEL,
        )

    def _build_finance_snapshot(self) -> dict[str, str]:
        ledger = AccountingLedgerService(self.db)
        inc = ledger.get_income_statement()
        cf = ledger.get_cash_flow_report()
        bs = ledger.get_balance_sheet()
        return {
            "total_revenue": str(inc.total_revenue),
            "total_cogs": str(inc.total_cogs),
            "gross_profit": str(inc.gross_profit),
            "total_operating_expense": str(inc.total_operating_expense),
            "net_profit": str(inc.net_profit),
            "net_cash_flow": str(cf.net_cash_flow),
            "total_assets": str(bs.total_assets),
            "total_liabilities": str(bs.total_liabilities),
            "balance_sheet_balanced": "YA" if bs.is_balanced else "TIDAK",
        }

    def query_owner_finance(self, question: str) -> OwnerFinanceQueryResponse:
        """Konsol AI Keuangan Owner (Ollama Lokal di Node 1; otomatis STANDBY jika Node 1 mati)."""
        metrics = self._build_finance_snapshot()
        system_context = (
            "Anda adalah analis keuangan internal SynchTech Solution. "
            "Jawab singkat dalam bahasa Indonesia HANYA berdasarkan angka resmi berikut:\n"
            + "\n".join(f"- {k}: {v}" for k, v in metrics.items())
            + f"\nPertanyaan Owner: {question}"
        )

        if not self.is_ollama_online():
            fallback = (
                "AI Lokal (Ollama) sedang STANDBY (Node 1 tidak terjangkau). "
                f"Ringkasan deterministik saat ini: Pendapatan Rp {Decimal(metrics['total_revenue']):,.0f}, "
                f"HPP Rp {Decimal(metrics['total_cogs']):,.0f}, "
                f"Beban Operasional Rp {Decimal(metrics['total_operating_expense']):,.0f}, "
                f"Laba Bersih Rp {Decimal(metrics['net_profit']):,.0f}, "
                f"Arus Kas Bersih Rp {Decimal(metrics['net_cash_flow']):,.0f}."
            ).replace(",", ".")
            return OwnerFinanceQueryResponse(
                provider=AIProvider.OLLAMA,
                status="STANDBY",
                answer=fallback,
                metrics_snapshot=metrics,
                cached=False,
            )

        try:
            url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
            data = self._post_json(
                url,
                {
                    "model": settings.OLLAMA_MODEL,
                    "prompt": system_context,
                    "stream": False,
                    "keep_alive": settings.OLLAMA_KEEP_ALIVE,
                    "options": {"num_thread": settings.OLLAMA_NUM_THREADS},
                },
                timeout=30.0,
            )
            answer = str(data.get("response") or "").strip() or "Tidak ada jawaban dari model lokal."
            return OwnerFinanceQueryResponse(
                provider=AIProvider.OLLAMA,
                status="OK",
                answer=answer,
                metrics_snapshot=metrics,
                cached=False,
            )
        except Exception as exc:
            return OwnerFinanceQueryResponse(
                provider=AIProvider.OLLAMA,
                status="STANDBY",
                answer=f"Gagal menghubungi Ollama lokal ({exc}). Gunakan ringkasan metrik deterministik.",
                metrics_snapshot=metrics,
                cached=False,
            )

    def _call_gemini_cached(
        self,
        *,
        task_type: str,
        raw_prompt: str,
        instruction_prefix: str,
        extra_redactions: list[str] | None = None,
    ) -> CloudAIResponse:
        sanitized = PIISanitizer.sanitize(raw_prompt, extra_redactions=extra_redactions)
        prompt_hash = self._hash_prompt(AIProvider.GEMINI, task_type, sanitized)

        cached = self._get_cache(prompt_hash)
        if cached is not None:
            return CloudAIResponse(
                provider=AIProvider.GEMINI,
                task_type=task_type,
                sanitized_prompt=sanitized,
                response_text=cached.response_text,
                cached=True,
                hit_count=cached.hit_count,
            )

        api_key = settings.GEMINI_API_KEY.strip()
        if not api_key:
            text = (
                "[Gemini API belum dikonfigurasi] Prompt telah disanitasi aman. "
                "Tambahkan GEMINI_API_KEY di .env untuk mengaktifkan asisten cloud."
            )
            return CloudAIResponse(
                provider=AIProvider.GEMINI,
                task_type=task_type,
                sanitized_prompt=sanitized,
                response_text=text,
                cached=False,
                hit_count=0,
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent?key={api_key}"
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"{instruction_prefix}\n\nData teknis tersanitasi:\n{sanitized}"}
                    ]
                }
            ]
        }
        data = self._post_json(url, payload, timeout=20.0)
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = str(parts[0].get("text") or "").strip() if parts else "Tidak ada respons dari Gemini."

        saved = self._save_cache(
            prompt_hash=prompt_hash,
            provider=AIProvider.GEMINI,
            task_type=task_type,
            sanitized_prompt=sanitized,
            response_text=text,
        )
        return CloudAIResponse(
            provider=AIProvider.GEMINI,
            task_type=task_type,
            sanitized_prompt=sanitized,
            response_text=saved.response_text,
            cached=False,
            hit_count=saved.hit_count,
        )

    def assist_diagnosis(
        self,
        *,
        brand: str,
        device_model: str,
        symptoms: str,
        ic_code: str | None = None,
    ) -> CloudAIResponse:
        raw = f"Perangkat: {brand} {device_model}\nGejala: {symptoms}\nKode IC: {ic_code or '-'}"
        instruction = (
            "Anda adalah asisten teknisi laptop board-level. "
            "Berikan daftar singkat kemungkinan penyebab, jalur tegangan/rail yang perlu diukur, "
            "dan langkah pengecekan aman dalam bahasa Indonesia."
        )
        return self._call_gemini_cached(
            task_type="DIAGNOSIS_ASSIST",
            raw_prompt=raw,
            instruction_prefix=instruction,
        )

    def translate_for_customer(
        self,
        *,
        technical_notes: str,
        ticket_status_label: str | None = None,
    ) -> CloudAIResponse:
        raw = f"Status: {ticket_status_label or '-'}\nCatatan Teknis: {technical_notes}"
        instruction = (
            "Ubah catatan teknis servis laptop berikut menjadi pesan singkat yang ramah, "
            "jujur, dan mudah dipahami pelanggan awam dalam bahasa Indonesia (tanpa menyebut harga)."
        )
        return self._call_gemini_cached(
            task_type="CUSTOMER_TRANSLATE",
            raw_prompt=raw,
            instruction_prefix=instruction,
        )
