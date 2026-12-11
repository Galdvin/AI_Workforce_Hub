"""Durable Event Outbox and Agent-to-Agent event dispatcher."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.events.ws_manager import ws_manager
from app.models.ai_automation import EventOutbox
from app.models.core import AgentEvent

logger = get_logger(__name__)


def enqueue_agent_event(
    db: Session,
    *,
    source_agent_id: str,
    target_agent_id: str | None,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    idempotency_key: str,
    payload: dict[str, Any],
) -> tuple[AgentEvent | None, bool]:
    """Create a durable AgentEvent + EventOutbox entry idempotently."""
    existing = db.query(EventOutbox).filter(EventOutbox.idempotency_key == idempotency_key).first()
    if existing:
        return None, False

    payload_str = json.dumps(payload, default=str)
    agent_event = AgentEvent(
        source_agent_id=source_agent_id,
        target_agent_id=target_agent_id,
        event_type=event_type,
        idempotency_key=idempotency_key,
        payload_json=payload_str,
        status="Pending",
    )
    outbox = EventOutbox(
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        idempotency_key=idempotency_key,
        payload_json=payload_str,
        status="Pending",
    )
    db.add(agent_event)
    db.add(outbox)
    db.commit()
    return agent_event, True


async def dispatch_pending_outbox(db: Session) -> int:
    """Process pending outbox events: notify WebSockets and optional n8n webhook."""
    settings = get_settings()
    pending = (
        db.query(EventOutbox)
        .filter(EventOutbox.status == "Pending")
        .order_by(EventOutbox.created_at.asc())
        .limit(50)
        .all()
    )
    dispatched_count = 0
    for item in pending:
        payload = json.loads(item.payload_json)
        await ws_manager.broadcast(item.event_type, payload)

        # Forward to n8n webhook if configured & reachable (non-blocking if n8n is offline)
        if settings.n8n_base_url:
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    await client.post(
                        f"{settings.n8n_base_url.rstrip('/')}/webhook/ai-workforce-hub",
                        json={
                            "event_type": item.event_type,
                            "aggregate_id": item.aggregate_id,
                            "idempotency_key": item.idempotency_key,
                            "payload": payload,
                        },
                        headers={"X-Webhook-Secret": settings.n8n_webhook_secret},
                    )
            except Exception as exc:
                logger.debug("Optional n8n webhook dispatch skipped/offline: %s", exc)

        item.status = "Dispatched"
        item.dispatched_at = datetime.now(timezone.utc)
        dispatched_count += 1

    if dispatched_count:
        db.commit()
    return dispatched_count
