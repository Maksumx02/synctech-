"""Konfigurasi aplikasi berbasis Pydantic Settings (profil PC Server & Mini Gateway)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Single source configuration untuk node PC Utama maupun Mini Gateway."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Identitas Aplikasi & Node
    APP_NAME: str = "SynchTech Solution Accounting"
    APP_ENV: str = "development"
    APP_DOMAIN: str = "synchtech.local"
    DEBUG: bool = False
    NODE_ORIGIN: Literal["PC", "GW"] = "PC"
    # Mode audit pra-peluncuran: Admin/Kasir diperlakukan setara SPV untuk menguji semua fungsi.
    # WAJIB false saat produksi.
    AUDIT_PRELAUNCH: bool = False
    NODE_PREFIX: str = "PC"

    # Database (PostgreSQL 16 di produksi, SQLite diperbolehkan untuk pengujian lokal)
    DATABASE_URL: str = "postgresql+psycopg://synchtech:CHANGE_ME@127.0.0.1:5432/synchtech_db"
    DB_POOL_SIZE: int | None = None
    DB_MAX_OVERFLOW: int | None = None
    DB_ECHO: bool = False

    # Keamanan Autentikasi
    JWT_SECRET_KEY: str = "CHANGE_ME_DEV_ONLY_MIN_32_RANDOM_CHARS"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=480, ge=5, le=10080)
    SYNC_SHARED_SECRET: str = "CHANGE_ME_INTERNAL_SYNC_SECRET"

    # Sinkronisasi Hybrid Active-Standby
    PC_API_URL: str = "http://192.168.1.10:8000"
    GW_API_URL: str = "http://127.0.0.1:8000"
    SYNC_INTERVAL_SECONDS: int = Field(default=15, ge=5, le=300)

    # Dual-AI Hybrid
    OLLAMA_BASE_URL: str = "http://192.168.1.10:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b-instruct-q4_K_M"
    OLLAMA_KEEP_ALIVE: str = "5m"
    OLLAMA_NUM_THREADS: int = Field(default=4, ge=1, le=16)

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"

    # Telegram & Scheduler Backup / Tutup Buku (WIB)
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_OWNER_CHAT_ID: str = ""
    TIMEZONE: str = "Asia/Jakarta"
    DAILY_CLOSING_HOUR: int = Field(default=21, ge=0, le=23)
    BACKUP_LOCAL_TIMES: str = "13:00,21:30"
    BACKUP_OFFSITE_TIME: str = "22:00"
    BACKUP_AES256_PASSPHRASE: str = ""

    # Frontend / Public QR Tracking
    PUBLIC_TRACKING_BASE_URL: str = "http://synchtech.local/track"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://synchtech.local",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    @field_validator("NODE_ORIGIN", mode="before")
    @classmethod
    def _normalize_node_origin(cls, value: str) -> str:
        normalized = str(value).strip().upper()
        if normalized not in ("PC", "GW"):
            raise ValueError("NODE_ORIGIN wajib bernilai 'PC' atau 'GW'.")
        return normalized

    @field_validator("NODE_PREFIX", mode="before")
    @classmethod
    def _normalize_node_prefix(cls, value: str) -> str:
        cleaned = str(value).strip().upper()
        if not cleaned or len(cleaned) > 6 or not cleaned.isalnum():
            raise ValueError("NODE_PREFIX harus alfanumerik 1-6 karakter (mis. 'PC' atau 'GW').")
        return cleaned

    @property
    def db_pool_size(self) -> int:
        """Alokasi connection pool menyesuaikan spesifikasi hardware (Blueprint Sec 6)."""
        if self.DB_POOL_SIZE is not None:
            return self.DB_POOL_SIZE
        # PC Server (i7-4790, 16GB, --workers 2) vs Mini Gateway (min 4GB, --workers 1)
        return 10 if self.NODE_ORIGIN == "PC" else 4

    @property
    def db_max_overflow(self) -> int:
        if self.DB_MAX_OVERFLOW is not None:
            return self.DB_MAX_OVERFLOW
        return 10 if self.NODE_ORIGIN == "PC" else 4

    @property
    def is_gateway_node(self) -> bool:
        return self.NODE_ORIGIN == "GW"

    @property
    def backup_local_time_list(self) -> list[str]:
        return [item.strip() for item in self.BACKUP_LOCAL_TIMES.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Kembalikan instance Settings ter-cache agar hemat memori & I/O."""
    return Settings()


settings = get_settings()
