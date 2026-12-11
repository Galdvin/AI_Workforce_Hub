"""Immutable Audit Logging service."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx, get_logger, sanitize_log_text
from app.models.core import AuditLog

audit_file_logger = get_logger("audit")


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    user_id: str | None = None,
    username: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry in SQL Server/DB and rotating audit.log."""
    corr_id = correlation_id_ctx.get()
    sanitized_details = sanitize_log_text(json.dumps(details or {}, default=str))
    entry = AuditLog(
        user_id=user_id,
        username=username,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=corr_id if corr_id != "-" else None,
        ip_address=ip_address,
        details_json=sanitized_details,
    )
    db.add(entry)
    db.commit()
    audit_file_logger.info(
        f"AUDIT {action} on {resource_type}({resource_id})",
        extra={"user_id": user_id or "-", "event_type": action},
    )
    return entry
