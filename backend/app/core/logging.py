"""Structured JSON logging with correlation IDs, secret masking, and log rotation."""
from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from typing import Any

from app.core.config import get_settings

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")
user_id_ctx: ContextVar[str] = ContextVar("user_id", default="-")

_SECRET_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1***REDACTED***"),
    (re.compile(r"(sk-[A-Za-z0-9]{8,})", re.IGNORECASE), "***REDACTED_KEY***"),
    (re.compile(r"(AIza[0-9A-Za-z\-_]{16,})"), "***REDACTED_KEY***"),
    (re.compile(r"(password|passwd|pwd|api_key|token|secret)\s*[:=]\s*['\"]?([^'\"\s,;]+)", re.IGNORECASE), r"\1=***REDACTED***"),
]


def sanitize_log_text(text: str) -> str:
    """Mask potential credentials, bearer tokens, and passwords in log strings."""
    if not text:
        return text
    sanitized = text
    for pattern, repl in _SECRET_PATTERNS:
        sanitized = pattern.sub(repl, sanitized)
    return sanitized


class JsonFormatter(logging.Formatter):
    """Structured JSON formatter emitting UTC timestamps and operational context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", correlation_id_ctx.get()),
            "user_id": getattr(record, "user_id", user_id_ctx.get()),
            "agent_id": getattr(record, "agent_id", None),
            "execution_id": getattr(record, "execution_id", None),
            "scraper_id": getattr(record, "scraper_id", None),
            "event_type": getattr(record, "event_type", None),
            "error_category": getattr(record, "error_category", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "message": sanitize_log_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = sanitize_log_text(self.formatException(record.exc_info))
        return json.dumps({k: v for k, v in payload.items() if v is not None}, ensure_ascii=False)


def configure_logging() -> None:
    """Configure operational and audit rotating JSON logs."""
    settings = get_settings()
    log_dir = settings.log_path
    formatter = JsonFormatter()

    root = logging.getLogger()
    root.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))
    root.handlers.clear()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    ops_handler = TimedRotatingFileHandler(
        filename=str(log_dir / "operational.log"),
        when="midnight",
        interval=1,
        backupCount=settings.log_retention_days,
        encoding="utf-8",
        utc=True,
    )
    ops_handler.setFormatter(formatter)
    root.addHandler(ops_handler)

    audit_logger = logging.getLogger("audit")
    audit_logger.propagate = False
    audit_logger.handlers.clear()
    audit_handler = TimedRotatingFileHandler(
        filename=str(log_dir / "audit.log"),
        when="midnight",
        interval=1,
        backupCount=max(settings.log_retention_days, 90),
        encoding="utf-8",
        utc=True,
    )
    audit_handler.setFormatter(formatter)
    audit_logger.addHandler(audit_handler)
    audit_logger.setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
