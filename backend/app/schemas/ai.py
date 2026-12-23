"""Pydantic v2 schemas untuk modul Dual-AI Hybrid (Ollama Lokal & Gemini Cloud tersanitasi)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.enums import AIProvider


class AIStatusResponse(BaseModel):
    ollama_status: str  # "ONLINE" | "STANDBY"
    ollama_model: str
    gemini_configured: bool
    gemini_model: str


class OwnerFinanceQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class OwnerFinanceQueryResponse(BaseModel):
    provider: AIProvider
    status: str  # "OK" | "STANDBY"
    answer: str
    metrics_snapshot: dict[str, str]
    cached: bool = False


class DiagnosisAssistRequest(BaseModel):
    brand: str = Field(default="", max_length=80)
    device_model: str = Field(min_length=1, max_length=120)
    symptoms: str = Field(min_length=3, max_length=2000)
    ic_code: str | None = Field(default=None, max_length=120)


class CustomerTranslateRequest(BaseModel):
    technical_notes: str = Field(min_length=3, max_length=2000)
    ticket_status_label: str | None = Field(default=None, max_length=64)


class CloudAIResponse(BaseModel):
    provider: AIProvider = AIProvider.GEMINI
    task_type: str
    sanitized_prompt: str
    response_text: str
    cached: bool
    hit_count: int
