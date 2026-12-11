"""Background scheduler using APScheduler for monitoring ticks, event outbox dispatch, and data.ready pipelines."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.agents.base.interface import TriggerMode
from app.agents.base.registry import agent_registry
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.events.outbox import dispatch_pending_outbox
from app.models.cleaning import CleaningJob
from app.models.core import AgentEvent

logger = get_logger(__name__)
scheduler = AsyncIOScheduler(timezone="UTC")


async def _run_scraper_monitoring_cycle() -> None:
    db = SessionLocal()
    try:
        await agent_registry.execute_agent(
            "agent-scraper-monitoring",
            db,
            trigger_mode=TriggerMode.SCHEDULED,
            triggered_by="scheduler",
            payload={},
        )
    except Exception as exc:
        logger.warning("Scheduled scraper monitoring tick error: %s", exc)
    finally:
        db.close()


async def _process_agent_events_and_outbox() -> None:
    db = SessionLocal()
    try:
        await dispatch_pending_outbox(db)
        pending_events = (
            db.query(AgentEvent)
            .filter(AgentEvent.status == "Pending", AgentEvent.event_type == "data.ready")
            .limit(10)
            .all()
        )
        for ev in pending_events:
            payload = json.loads(ev.payload_json)
            from pathlib import Path
            file_path = payload.get("file_path")
            if file_path:
                file_name = Path(file_path).name
                job = CleaningJob(
                    job_id=str(uuid.uuid4()),
                    job_name=f"AutoClean: {payload.get('scraper_name', 'Scraper')}",
                    template_id=payload.get("template_id"),
                    source_file_name=file_name,
                    source_file_path=file_path,
                    source_format=payload.get("output_format", "csv"),
                    status="Queued",
                    config_json=json.dumps({"domain": "Hotel", "use_ai": True}),
                    created_by="agent-scraper-monitoring",
                )
                db.add(job)
                db.commit()
                await agent_registry.execute_agent(
                    "agent-data-cleaning",
                    db,
                    trigger_mode=TriggerMode.AGENT_TO_AGENT,
                    triggered_by="agent-scraper-monitoring",
                    payload={"job_id": job.job_id, "domain": "Hotel"},
                )
            ev.status = "Processed"
            ev.processed_at = datetime.now(timezone.utc)
            db.commit()
    except Exception as exc:
        logger.warning("Outbox/event processor error: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    settings = get_settings()
    if not scheduler.running:
        scheduler.add_job(
            _run_scraper_monitoring_cycle,
            "interval",
            seconds=settings.default_monitoring_interval_seconds,
            id="scraper_monitoring_cycle",
            replace_existing=True,
        )
        scheduler.add_job(
            _process_agent_events_and_outbox,
            "interval",
            seconds=settings.n8n_outbox_poll_interval_seconds,
            id="event_outbox_processor",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler started (monitoring=%ss)", settings.default_monitoring_interval_seconds)


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
