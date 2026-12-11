"""Scraper Registry, Control, Heartbeat, Health, Logs, and Executions API endpoints."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.base.registry import agent_registry
from app.core.database import get_db
from app.events.ws_manager import ws_manager
from app.models.core import User
from app.models.scraper import (
    ScraperConfiguration,
    ScraperExecution,
    ScraperHealthMetric,
    ScraperHeartbeat,
    ScraperIncident,
    ScraperMaster,
    ScraperRecoveryAttempt,
)
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event
from app.services.scraper_control_service import (
    read_scraper_logs,
    start_approved_scraper,
    stop_approved_scraper,
)

router = APIRouter(prefix="/scrapers", tags=["Scrapers"])


class ScraperCreateRequest(BaseModel):
    scraper_name: str
    description: str | None = None
    technology: str
    target_source: str | None = None
    server_name: str = "localhost"
    execution_path: str | None = None
    working_directory: str | None = None
    executable_path: str | None = None
    approved_arguments: list[str] = []
    schedule_cron: str | None = None
    expected_duration_seconds: int = 300
    monitoring_interval_seconds: int = 60
    log_file_path: str | None = None
    output_file_path: str | None = None
    output_format: str | None = "csv"
    expected_min_records: int = 1
    expected_max_records: int | None = None
    database_connection_ref: str | None = None
    destination_table: str | None = None
    heartbeat_enabled: bool = False
    heartbeat_timeout_seconds: int = 180
    retry_limit: int = 3
    restart_allowed: bool = False
    notification_recipients: list[str] = []
    owner: str | None = None
    priority: str = "Medium"
    is_active: bool = True
    api_endpoint_url: str | None = None
    expected_selectors: list[str] = []
    custom_error_patterns: list[dict[str, Any]] = []
    auto_trigger_cleaning: bool = False
    cleaning_template_id: str | None = None


class HeartbeatRequest(BaseModel):
    execution_id: str | None = None
    process_status: str = "Running"
    processed_record_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    current_stage: str | None = None
    error_summary: str | None = None


@router.get("")
def list_scrapers(
    status_filter: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("scrapers:read")),
):
    q = db.query(ScraperMaster)
    if status_filter:
        q = q.filter(ScraperMaster.current_status == status_filter)
    if search:
        q = q.filter(ScraperMaster.scraper_name.ilike(f"%{search}%"))
    rows = q.order_by(ScraperMaster.scraper_name.asc()).all()

    items = []
    for s in rows:
        last_exec = (
            db.query(ScraperExecution)
            .filter(ScraperExecution.scraper_id == s.scraper_id)
            .order_by(ScraperExecution.started_at.desc())
            .first()
        )
        last_hb = (
            db.query(ScraperHeartbeat)
            .filter(ScraperHeartbeat.scraper_id == s.scraper_id)
            .order_by(ScraperHeartbeat.received_at.desc())
            .first()
        )
        last_metric = (
            db.query(ScraperHealthMetric)
            .filter(ScraperHealthMetric.scraper_id == s.scraper_id)
            .order_by(ScraperHealthMetric.recorded_at.desc())
            .first()
        )
        open_inc = (
            db.query(ScraperIncident)
            .filter(ScraperIncident.scraper_id == s.scraper_id, ScraperIncident.status.notin_(["Resolved", "Closed"]))
            .count()
        )
        total_execs = db.query(ScraperExecution).filter(ScraperExecution.scraper_id == s.scraper_id).count()
        ok_execs = (
            db.query(ScraperExecution)
            .filter(ScraperExecution.scraper_id == s.scraper_id, ScraperExecution.status == "Completed")
            .count()
        )
        items.append({
            "scraper_id": s.scraper_id,
            "scraper_name": s.scraper_name,
            "description": s.description,
            "technology": s.technology,
            "target_source": s.target_source,
            "server_name": s.server_name,
            "schedule_cron": s.schedule_cron,
            "current_status": s.current_status,
            "priority": s.priority,
            "owner": s.owner,
            "is_active": s.is_active,
            "restart_allowed": s.restart_allowed,
            "retry_limit": s.retry_limit,
            "expected_min_records": s.expected_min_records,
            "last_execution_at": last_exec.started_at.isoformat() if last_exec else None,
            "last_duration_seconds": last_exec.duration_seconds if last_exec else None,
            "processed_records": last_exec.processed_records if last_exec else (last_hb.processed_record_count if last_hb else 0),
            "last_heartbeat_at": last_hb.received_at.isoformat() if last_hb else None,
            "cpu_percent": last_metric.cpu_percent if last_metric else 0.0,
            "memory_mb": last_metric.memory_mb if last_metric else 0.0,
            "success_rate": round((ok_execs / total_execs) * 100.0, 1) if total_execs else 100.0,
            "open_incidents": open_inc,
        })
    return {"items": items, "total": len(items)}


@router.post("")
def create_scraper(
    body: ScraperCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("scrapers:write")),
):
    if db.query(ScraperMaster).filter(ScraperMaster.scraper_name == body.scraper_name).first():
        raise HTTPException(status_code=409, detail="Scraper name already exists")
    scraper = ScraperMaster(
        scraper_name=body.scraper_name,
        description=body.description,
        technology=body.technology,
        target_source=body.target_source,
        server_name=body.server_name,
        execution_path=body.execution_path,
        working_directory=body.working_directory,
        executable_path=body.executable_path,
        approved_arguments_json=json.dumps(body.approved_arguments),
        schedule_cron=body.schedule_cron,
        expected_duration_seconds=body.expected_duration_seconds,
        monitoring_interval_seconds=body.monitoring_interval_seconds,
        log_file_path=body.log_file_path,
        output_file_path=body.output_file_path,
        output_format=body.output_format,
        expected_min_records=body.expected_min_records,
        expected_max_records=body.expected_max_records,
        database_connection_ref=body.database_connection_ref,
        destination_table=body.destination_table,
        heartbeat_enabled=body.heartbeat_enabled,
        heartbeat_timeout_seconds=body.heartbeat_timeout_seconds,
        retry_limit=body.retry_limit,
        restart_allowed=body.restart_allowed,
        notification_recipients_json=json.dumps(body.notification_recipients),
        owner=body.owner or user.username,
        priority=body.priority,
        is_active=body.is_active,
        current_status="Scheduled" if body.is_active else "Disabled",
    )
    db.add(scraper)
    db.flush()
    db.add(
        ScraperConfiguration(
            scraper_id=scraper.scraper_id,
            api_endpoint_url=body.api_endpoint_url,
            expected_selectors_json=json.dumps(body.expected_selectors),
            custom_error_patterns_json=json.dumps(body.custom_error_patterns),
            auto_trigger_cleaning=body.auto_trigger_cleaning,
            cleaning_template_id=body.cleaning_template_id,
        )
    )
    db.commit()
    record_audit_event(db, action="scraper.registered", resource_type="ScraperMaster", resource_id=scraper.scraper_id, user_id=user.user_id, username=user.username)
    return {"scraper_id": scraper.scraper_id, "scraper_name": scraper.scraper_name}


@router.get("/executions/all")
def list_all_scraper_executions(
    limit: int = Query(100, ge=1, le=300),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("scrapers:read")),
):
    rows = db.query(ScraperExecution).order_by(ScraperExecution.started_at.desc()).limit(limit).all()
    names = {s.scraper_id: s.scraper_name for s in db.query(ScraperMaster).all()}
    return {
        "items": [
            {
                "execution_id": e.execution_id,
                "scraper_id": e.scraper_id,
                "scraper_name": names.get(e.scraper_id, e.scraper_id),
                "process_id": e.process_id,
                "trigger_type": e.trigger_type,
                "status": e.status,
                "processed_records": e.processed_records,
                "success_count": e.success_count,
                "failure_count": e.failure_count,
                "error_category": e.error_category,
                "started_at": e.started_at.isoformat(),
                "duration_seconds": e.duration_seconds,
            }
            for e in rows
        ]
    }


@router.get("/recovery/all")
def list_all_recovery_attempts(
    limit: int = Query(100, ge=1, le=300),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("scrapers:read")),
):
    rows = db.query(ScraperRecoveryAttempt).order_by(ScraperRecoveryAttempt.attempted_at.desc()).limit(limit).all()
    names = {s.scraper_id: s.scraper_name for s in db.query(ScraperMaster).all()}
    return {
        "items": [
            {
                "attempt_id": r.attempt_id,
                "scraper_id": r.scraper_id,
                "scraper_name": names.get(r.scraper_id, r.scraper_id),
                "incident_id": r.incident_id,
                "policy_action": r.policy_action,
                "attempt_number": r.attempt_number,
                "delay_seconds": r.delay_seconds,
                "outcome": r.outcome,
                "notes": r.notes,
                "attempted_at": r.attempted_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/{scraper_id}")
def get_scraper(scraper_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("scrapers:read"))):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    cfg = db.query(ScraperConfiguration).filter(ScraperConfiguration.scraper_id == scraper_id).first()
    return {
        "scraper_id": s.scraper_id,
        "scraper_name": s.scraper_name,
        "description": s.description,
        "technology": s.technology,
        "target_source": s.target_source,
        "server_name": s.server_name,
        "execution_path": s.execution_path,
        "working_directory": s.working_directory,
        "executable_path": s.executable_path,
        "approved_arguments": json.loads(s.approved_arguments_json or "[]"),
        "schedule_cron": s.schedule_cron,
        "expected_duration_seconds": s.expected_duration_seconds,
        "monitoring_interval_seconds": s.monitoring_interval_seconds,
        "log_file_path": s.log_file_path,
        "output_file_path": s.output_file_path,
        "output_format": s.output_format,
        "expected_min_records": s.expected_min_records,
        "expected_max_records": s.expected_max_records,
        "heartbeat_enabled": s.heartbeat_enabled,
        "retry_limit": s.retry_limit,
        "restart_allowed": s.restart_allowed,
        "owner": s.owner,
        "priority": s.priority,
        "current_status": s.current_status,
        "is_active": s.is_active,
        "auto_trigger_cleaning": cfg.auto_trigger_cleaning if cfg else False,
        "api_endpoint_url": cfg.api_endpoint_url if cfg else None,
    }


@router.put("/{scraper_id}")
def update_scraper(
    scraper_id: str,
    body: ScraperCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("scrapers:write")),
):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    s.scraper_name = body.scraper_name
    s.description = body.description
    s.technology = body.technology
    s.target_source = body.target_source
    s.execution_path = body.execution_path
    s.working_directory = body.working_directory
    s.executable_path = body.executable_path
    s.approved_arguments_json = json.dumps(body.approved_arguments)
    s.schedule_cron = body.schedule_cron
    s.log_file_path = body.log_file_path
    s.output_file_path = body.output_file_path
    s.output_format = body.output_format
    s.expected_min_records = body.expected_min_records
    s.heartbeat_enabled = body.heartbeat_enabled
    s.retry_limit = body.retry_limit
    s.restart_allowed = body.restart_allowed
    s.priority = body.priority
    s.is_active = body.is_active
    s.row_version += 1

    cfg = db.query(ScraperConfiguration).filter(ScraperConfiguration.scraper_id == scraper_id).first()
    if cfg:
        cfg.api_endpoint_url = body.api_endpoint_url
        cfg.expected_selectors_json = json.dumps(body.expected_selectors)
        cfg.custom_error_patterns_json = json.dumps(body.custom_error_patterns)
        cfg.auto_trigger_cleaning = body.auto_trigger_cleaning
        cfg.cleaning_template_id = body.cleaning_template_id
    db.commit()
    record_audit_event(db, action="scraper.updated", resource_type="ScraperMaster", resource_id=scraper_id, user_id=user.user_id, username=user.username)
    return {"scraper_id": scraper_id, "updated": True}


@router.post("/{scraper_id}/start")
def start_scraper(scraper_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("scrapers:control"))):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    try:
        exec_row = start_approved_scraper(db, s, user.username)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit_event(db, action="scraper.started", resource_type="ScraperMaster", resource_id=scraper_id, user_id=user.user_id, username=user.username)
    return {"scraper_id": scraper_id, "execution_id": exec_row.execution_id, "process_id": exec_row.process_id}


@router.post("/{scraper_id}/stop")
def stop_scraper(scraper_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("scrapers:control"))):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    terminated = stop_approved_scraper(db, s, user.username)
    record_audit_event(db, action="scraper.stopped", resource_type="ScraperMaster", resource_id=scraper_id, user_id=user.user_id, username=user.username)
    return {"scraper_id": scraper_id, "terminated": terminated}


@router.post("/{scraper_id}/restart")
def restart_scraper(scraper_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("scrapers:control"))):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    if not s.restart_allowed:
        raise HTTPException(status_code=403, detail="Restart is not authorized for this scraper.")
    stop_approved_scraper(db, s, user.username)
    exec_row = start_approved_scraper(db, s, user.username)
    record_audit_event(db, action="scraper.restarted", resource_type="ScraperMaster", resource_id=scraper_id, user_id=user.user_id, username=user.username)
    return {"scraper_id": scraper_id, "execution_id": exec_row.execution_id, "process_id": exec_row.process_id}


@router.post("/{scraper_id}/heartbeat")
async def receive_heartbeat(scraper_id: str, body: HeartbeatRequest, db: Session = Depends(get_db)):
    """Lightweight authenticated/worker heartbeat endpoint for Perl, Python, and Node scrapers."""
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    hb = ScraperHeartbeat(
        scraper_id=scraper_id,
        execution_id=body.execution_id,
        process_status=body.process_status,
        processed_record_count=body.processed_record_count,
        success_count=body.success_count,
        failure_count=body.failure_count,
        current_stage=body.current_stage,
        error_summary=body.error_summary,
    )
    db.add(hb)

    if body.execution_id:
        ex = db.query(ScraperExecution).filter(ScraperExecution.execution_id == body.execution_id).first()
        if ex:
            ex.processed_records = body.processed_record_count
            ex.success_count = body.success_count
            ex.failure_count = body.failure_count
            ex.status = body.process_status
            if body.error_summary:
                ex.error_summary = body.error_summary
            if body.process_status in {"Completed", "Failed"}:
                ex.completed_at = datetime.now(timezone.utc)
                ex.duration_seconds = round((ex.completed_at - ex.started_at.replace(tzinfo=timezone.utc)).total_seconds(), 2)

    s.current_status = "Healthy" if body.process_status == "Completed" else body.process_status
    db.commit()

    await ws_manager.broadcast(
        "scraper.heartbeat",
        {"scraper_id": scraper_id, "status": s.current_status, "processed": body.processed_record_count},
    )

    if body.process_status in {"Completed", "Failed"}:
        monitor = agent_registry.get("agent-scraper-monitoring")
        if monitor:
            await monitor.evaluate_scraper(db, s)

    return {"received": True, "scraper_status": s.current_status}


@router.get("/{scraper_id}/health")
async def check_scraper_health(scraper_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("scrapers:read"))):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    monitor = agent_registry.get("agent-scraper-monitoring")
    if monitor:
        return await monitor.evaluate_scraper(db, s)
    return {"scraper_id": scraper_id, "status": s.current_status}


@router.get("/{scraper_id}/logs")
def get_scraper_logs(
    scraper_id: str,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("scrapers:read")),
):
    s = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == scraper_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Scraper not found")
    return {"items": read_scraper_logs(db, s, limit=limit)}


@router.get("/{scraper_id}/executions")
def get_scraper_executions(
    scraper_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("scrapers:read")),
):
    rows = (
        db.query(ScraperExecution)
        .filter(ScraperExecution.scraper_id == scraper_id)
        .order_by(ScraperExecution.started_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "execution_id": e.execution_id,
                "process_id": e.process_id,
                "trigger_type": e.trigger_type,
                "status": e.status,
                "processed_records": e.processed_records,
                "success_count": e.success_count,
                "failure_count": e.failure_count,
                "exit_code": e.exit_code,
                "error_category": e.error_category,
                "error_summary": e.error_summary,
                "started_at": e.started_at.isoformat(),
                "completed_at": e.completed_at.isoformat() if e.completed_at else None,
                "duration_seconds": e.duration_seconds,
            }
            for e in rows
        ]
    }


@router.get("/{scraper_id}/recovery-history")
def get_recovery_history(scraper_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("scrapers:read"))):
    rows = (
        db.query(ScraperRecoveryAttempt)
        .filter(ScraperRecoveryAttempt.scraper_id == scraper_id)
        .order_by(ScraperRecoveryAttempt.attempted_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "attempt_id": r.attempt_id,
                "incident_id": r.incident_id,
                "policy_action": r.policy_action,
                "attempt_number": r.attempt_number,
                "delay_seconds": r.delay_seconds,
                "outcome": r.outcome,
                "notes": r.notes,
                "attempted_at": r.attempted_at.isoformat(),
            }
            for r in rows
        ]
    }
