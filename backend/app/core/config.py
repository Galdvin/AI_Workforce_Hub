"""Application configuration using Pydantic Settings."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


def _default_dev_secret() -> str:
    secret_file = ROOT_DIR / "storage" / ".dev_secret_key"
    try:
        if secret_file.exists():
            val = secret_file.read_text(encoding="utf-8").strip()
            if len(val) >= 32:
                return val
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        val = secrets.token_hex(32)
        secret_file.write_text(val, encoding="utf-8")
        return val
    except OSError:
        return secrets.token_hex(32)


class Settings(BaseSettings):
    """Centralized configuration loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Workforce Hub"
    app_env: str = "development"
    app_debug: bool = False
    app_timezone: str = "Asia/Kolkata"
    api_v1_prefix: str = "/api/v1"

    secret_key: str = Field(default_factory=_default_dev_secret)
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = f"sqlite:///{(ROOT_DIR / 'storage' / 'ai_workforce_hub_dev.db').as_posix()}"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_echo: bool = False

    credential_encryption_key: str = ""
    max_upload_size_mb: int = 100
    allowed_upload_extensions: str = ".xlsx,.xls,.csv,.tsv,.txt,.json,.xml"
    enable_production_db_writes: bool = False

    ai_default_provider: str = "none"
    ai_request_timeout_seconds: int = 30
    ai_max_retries: int = 2
    ai_daily_cost_limit_usd: float = 25.0
    ai_monthly_cost_limit_usd: float = 500.0
    ai_circuit_breaker_threshold: int = 5
    ai_circuit_breaker_reset_seconds: int = 120
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""

    default_monitoring_interval_seconds: int = 60
    default_max_retries: int = 3
    default_min_quality_score: float = 95.0
    enable_auto_scraper_restart: bool = False
    enable_auto_fuzzy_merge: bool = False

    n8n_base_url: str = "http://localhost:5678"
    n8n_webhook_secret: str = ""
    n8n_outbox_poll_interval_seconds: int = 10

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@aiworkforcehub.local"
    smtp_use_tls: bool = True
    slack_webhook_url: str = ""
    teams_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    storage_root: str = str(ROOT_DIR / "storage")
    log_dir: str = str(ROOT_DIR / "logs")
    log_level: str = "INFO"
    log_retention_days: int = 30
    demo_mode: bool = False

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_upload_extensions.split(",") if e.strip()}

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_root)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()

    @property
    def log_path(self) -> Path:
        p = Path(self.log_dir)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
