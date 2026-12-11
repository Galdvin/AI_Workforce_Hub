"""Multi-channel Notification Dispatcher with cooldown deduplication and secret redaction."""
from __future__ import annotations

import json
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger, sanitize_log_text
from app.events.ws_manager import ws_manager
from app.models.ai_automation import NotificationConfiguration, NotificationHistory
from app.security.crypto import decrypt_secret

logger = get_logger(__name__)

SEVERITY_ORDER = {"Information": 0, "Low": 1, "Medium": 2, "High": 3, "Critical": 4}


async def send_notification(
    db: Session,
    *,
    event_type: str,
    severity: str,
    subject: str,
    body: str,
    deduplication_key: str | None = None,
    cooldown_minutes: int = 15,
) -> list[NotificationHistory]:
    """Dispatch sanitized notifications across enabled channels respecting severity and cooldown."""
    safe_subject = sanitize_log_text(subject)[:300]
    safe_body = sanitize_log_text(body)

    if deduplication_key:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)
        recent = (
            db.query(NotificationHistory)
            .filter(
                NotificationHistory.deduplication_key == deduplication_key,
                NotificationHistory.sent_at >= cutoff,
            )
            .first()
        )
        if recent:
            return []

    records: list[NotificationHistory] = []
    # Always emit in-app WebSocket notification
    in_app = NotificationHistory(
        event_type=event_type,
        channel="in_app",
        severity=severity,
        recipient="dashboard",
        subject=safe_subject,
        message_body=safe_body,
        delivery_status="Delivered",
        deduplication_key=deduplication_key,
    )
    db.add(in_app)
    records.append(in_app)
    await ws_manager.broadcast(
        "notification",
        {"event_type": event_type, "severity": severity, "subject": safe_subject, "body": safe_body},
    )

    configs = db.query(NotificationConfiguration).filter(NotificationConfiguration.is_enabled == True).all()  # noqa: E712
    sev_val = SEVERITY_ORDER.get(severity, 2)
    settings = get_settings()

    for cfg in configs:
        if sev_val < SEVERITY_ORDER.get(cfg.min_severity, 2):
            continue
        recipients = json.loads(cfg.recipients_json or "[]")
        endpoint = decrypt_secret(cfg.endpoint_encrypted or "")
        status = "Delivered"
        err_msg = None

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                if cfg.channel == "slack":
                    url = endpoint or settings.slack_webhook_url
                    if url:
                        r = await client.post(url, json={"text": f"[{severity}] {safe_subject}\n{safe_body}"})
                        r.raise_for_status()
                elif cfg.channel == "teams":
                    url = endpoint or settings.teams_webhook_url
                    if url:
                        r = await client.post(url, json={"title": safe_subject, "text": safe_body})
                        r.raise_for_status()
                elif cfg.channel == "telegram":
                    token = endpoint or settings.telegram_bot_token
                    chat_id = recipients[0] if recipients else settings.telegram_chat_id
                    if token and chat_id:
                        r = await client.post(
                            f"https://api.telegram.org/bot{token}/sendMessage",
                            json={"chat_id": chat_id, "text": f"[{severity}] {safe_subject}\n{safe_body}"},
                        )
                        r.raise_for_status()
                elif cfg.channel in {"n8n", "whatsapp"} and endpoint:
                    r = await client.post(endpoint, json={"event_type": event_type, "severity": severity, "subject": safe_subject, "body": safe_body})
                    r.raise_for_status()
                elif cfg.channel == "email" and settings.smtp_host and recipients:
                    msg = EmailMessage()
                    msg["Subject"] = f"[{severity}] {safe_subject}"
                    msg["From"] = settings.smtp_from_email
                    msg["To"] = ", ".join(recipients)
                    msg.set_content(safe_body)
                    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as srv:
                        if settings.smtp_use_tls:
                            srv.starttls()
                        if settings.smtp_username and settings.smtp_password:
                            srv.login(settings.smtp_username, settings.smtp_password)
                        srv.send_message(msg)
        except Exception as exc:
            status = "Failed"
            err_msg = sanitize_log_text(str(exc))[:500]
            logger.warning("Notification delivery failed on channel %s: %s", cfg.channel, err_msg)

        hist = NotificationHistory(
            event_type=event_type,
            channel=cfg.channel,
            severity=severity,
            recipient=", ".join(recipients) if recipients else cfg.name,
            subject=safe_subject,
            message_body=safe_body,
            delivery_status=status,
            error_message=err_msg,
            deduplication_key=deduplication_key,
        )
        db.add(hist)
        records.append(hist)

    db.commit()
    return records
