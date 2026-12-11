"""Reporting, Webhooks, Health/Ready, and Administration API endpoints."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

import psutil
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.agents.base.interface import TriggerMode
from app.agents.base.registry import agent_registry
from app.agents.scraper_monitoring.incidents import compute_mttr_mttd_minutes
from app.core.config import get_settings
from app.core.database import get_db
from app.events.outbox import enqueue_agent_event
from app.models.ai_automation import (
    AIProviderConfiguration,
    AIUsageMetric,
    NotificationConfiguration,
    NotificationHistory,
    WebhookEvent,
    WorkflowConfiguration,
)
from app.models.cleaning import CleaningJob, DataQualityMetric, DataReviewQueue
from app.models.core import AgentEvent, AgentExecution, AgentMaster, AuditLog, Role, SystemSetting, User
from app.models.scraper import (
    ScraperExecution,
    ScraperIncident,
    ScraperMaster,
    ScraperRecoveryAttempt,
)
from app.security.crypto import encrypt_secret, hash_password, mask_secret
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event

reports_router = APIRouter(prefix="/reports", tags=["Reports"])
webhooks_router = APIRouter(prefix="/webhooks", tags=["Webhooks"])
admin_router = APIRouter(prefix="/admin", tags=["Administration"])
health_router = APIRouter(tags=["System Health"])


class AIProviderCreate(BaseModel):
    provider_name: str
    display_name: str
    base_url: str | None = None
    model_identifier: str
    api_key: str | None = None
    is_default: bool = False
    is_enabled: bool = True
    daily_cost_limit_usd: float = 25.0
    monthly_cost_limit_usd: float = 500.0


class NotificationConfigCreate(BaseModel):
    channel: str
    name: str
    min_severity: str = "Medium"
    cooldown_minutes: int = 15
    recipients: list[str]
    endpoint_secret: str | None = None
    is_enabled: bool = True


class CreateUserRequest(BaseModel):
    username: str
    email: str
    full_name: str
    password: str
    roles: list[str] = ["Read-only User"]


class SettingUpdate(BaseModel):
    setting_value: str


class WebhookPayload(BaseModel):
    idempotency_key: str | None = None
    scraper_id: str | None = None
    file_path: str | None = None
    output_format: str = "csv"
    payload: dict[str, Any] = {}


@health_router.get("/health")
def health_check():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@health_router.get("/ready")
def readiness_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ready",
        "database": "connected",
        "registered_agents": len(agent_registry.list_agents()),
    }


@reports_router.get("/dashboard")
def get_dashboard_metrics(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    agents = db.query(AgentMaster).all()
    scrapers = db.query(ScraperMaster).all()
    jobs = db.query(CleaningJob).all()
    incidents = db.query(ScraperIncident).all()
    usage = db.query(AIUsageMetric).all()
    pending_reviews = db.query(DataReviewQueue).filter(DataReviewQueue.review_status == "Pending").count()
    recoveries = db.query(ScraperRecoveryAttempt).filter(ScraperRecoveryAttempt.outcome == "Succeeded").count()

    scored_jobs = [j.final_quality_score for j in jobs if j.final_quality_score is not None]
    avg_quality = round(sum(scored_jobs) / len(scored_jobs), 2) if scored_jobs else 0.0

    status_counts: dict[str, int] = {}
    for s in scrapers:
        status_counts[s.current_status] = status_counts.get(s.current_status, 0) + 1

    err_dist: dict[str, int] = {}
    for inc in incidents:
        err_dist[inc.error_category] = err_dist.get(inc.error_category, 0) + inc.occurrence_count

    recent_execs = db.query(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(10).all()

    return {
        "kpis": {
            "total_agents": len(agents),
            "active_agents": sum(1 for a in agents if a.is_enabled),
            "total_scrapers": len(scrapers),
            "running_scrapers": status_counts.get("Running", 0),
            "healthy_scrapers": status_counts.get("Healthy", 0) + status_counts.get("Scheduled", 0),
            "failed_scrapers": status_counts.get("Failed", 0),
            "warning_scrapers": status_counts.get("Warning", 0),
            "total_processed_records": sum(j.processed_records for j in jobs),
            "corrected_records": sum(j.corrected_records for j in jobs),
            "rejected_records": sum(j.rejected_records for j in jobs),
            "pending_review_records": pending_reviews,
            "overall_quality_score": avg_quality,
            "open_incidents": sum(1 for i in incidents if i.status not in {"Resolved", "Closed"}),
            "critical_incidents": sum(1 for i in incidents if i.severity == "Critical" and i.status not in {"Resolved", "Closed"}),
            "successful_recoveries": recoveries,
            "ai_requests": sum(u.request_count for u in usage),
            "ai_tokens": sum(u.total_tokens for u in usage),
            "ai_estimated_cost_usd": round(sum(float(u.estimated_cost_usd) for u in usage), 4),
        },
        "scraper_status_distribution": [{"status": k, "count": v} for k, v in status_counts.items()],
        "error_category_distribution": [{"category": k, "count": v} for k, v in err_dist.items()],
        "quality_trend": [
            {
                "job_name": j.job_name,
                "original_score": j.original_quality_score or 0,
                "final_score": j.final_quality_score or 0,
                "records": j.processed_records,
                "created_at": j.created_at.isoformat(),
            }
            for j in sorted(jobs, key=lambda x: x.created_at)[-12:]
        ],
        "recent_activities": [
            {
                "execution_id": e.execution_id,
                "agent_id": e.agent_id,
                "trigger_mode": e.trigger_mode,
                "status": e.status,
                "duration_ms": e.duration_ms,
                "started_at": e.started_at.isoformat(),
            }
            for e in recent_execs
        ],
        "agents": [
            {
                "agent_id": a.agent_id,
                "agent_name": a.agent_name,
                "health_status": a.health_status,
                "execution_status": a.execution_status,
            }
            for a in agents
        ],
    }


@reports_router.get("/data-quality")
def report_data_quality(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    rows = db.query(DataQualityMetric).order_by(DataQualityMetric.created_at.desc()).limit(50).all()
    jobs = {j.job_id: j.job_name for j in db.query(CleaningJob).all()}
    return {
        "items": [
            {
                "job_id": r.job_id,
                "job_name": jobs.get(r.job_id, r.job_id),
                "completeness_score": r.completeness_score,
                "validity_score": r.validity_score,
                "consistency_score": r.consistency_score,
                "uniqueness_score": r.uniqueness_score,
                "language_format_score": r.language_format_score,
                "overall_original_score": r.overall_original_score,
                "overall_final_score": r.overall_final_score,
                "passed_threshold": r.passed_threshold,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@reports_router.get("/scraper-health")
def report_scraper_health(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    scrapers = db.query(ScraperMaster).all()
    mttr = compute_mttr_mttd_minutes(db)
    return {
        "metrics": mttr,
        "scrapers": [
            {
                "scraper_id": s.scraper_id,
                "scraper_name": s.scraper_name,
                "technology": s.technology,
                "status": s.current_status,
                "total_executions": db.query(ScraperExecution).filter(ScraperExecution.scraper_id == s.scraper_id).count(),
            }
            for s in scrapers
        ],
    }


@reports_router.get("/incidents")
def report_incidents(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    rows = db.query(ScraperIncident).order_by(ScraperIncident.last_occurrence_at.desc()).limit(100).all()
    return {
        "mttr_mttd": compute_mttr_mttd_minutes(db),
        "total": len(rows),
        "items": [
            {
                "incident_id": i.incident_id,
                "title": i.title,
                "error_category": i.error_category,
                "severity": i.severity,
                "status": i.status,
                "occurrence_count": i.occurrence_count,
                "detected_at": i.detected_at.isoformat(),
                "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
            }
            for i in rows
        ],
    }


@reports_router.get("/ai-usage")
def report_ai_usage(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    rows = db.query(AIUsageMetric).order_by(AIUsageMetric.usage_date.desc()).limit(60).all()
    return {
        "items": [
            {
                "usage_date": r.usage_date.isoformat(),
                "provider_name": r.provider_name,
                "request_count": r.request_count,
                "cache_hit_count": r.cache_hit_count,
                "total_tokens": r.total_tokens,
                "estimated_cost_usd": float(r.estimated_cost_usd),
            }
            for r in rows
        ]
    }


@reports_router.get("/daily-summary")
def report_daily_summary(db: Session = Depends(get_db), _user: User = Depends(require_permission("reports:read"))):
    dash = get_dashboard_metrics(db, _user)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": dash["kpis"],
        "mttr_mttd": compute_mttr_mttd_minutes(db),
    }


@reports_router.get("/timeline")
def get_activity_timeline(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("agents:read")),
):
    execs = db.query(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(limit).all()
    audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    events = db.query(AgentEvent).order_by(AgentEvent.created_at.desc()).limit(limit).all()

    timeline = []
    for e in execs:
        timeline.append({
            "id": e.execution_id,
            "kind": "agent_execution",
            "title": f"{e.agent_id} ({e.trigger_mode})",
            "actor": e.triggered_by or "system",
            "status": e.status,
            "details": f"Duration: {e.duration_ms or 0}ms | AI tokens: {e.ai_tokens_used}",
            "timestamp": e.started_at.isoformat(),
        })
    for a in audits:
        timeline.append({
            "id": a.audit_id,
            "kind": "audit",
            "title": a.action,
            "actor": a.username or "system",
            "status": "Completed",
            "details": f"{a.resource_type} ({a.resource_id or '-'})",
            "timestamp": a.created_at.isoformat(),
        })
    for ev in events:
        timeline.append({
            "id": ev.event_id,
            "kind": "agent_event",
            "title": f"{ev.event_type}: {ev.source_agent_id} → {ev.target_agent_id or '*'}",
            "actor": ev.source_agent_id,
            "status": ev.status,
            "details": f"Idempotency: {ev.idempotency_key}",
            "timestamp": ev.created_at.isoformat(),
        })

    timeline.sort(key=lambda x: x["timestamp"], reverse=True)
    return {"items": timeline[:limit]}


@admin_router.get("/webhooks")
def list_webhook_events(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("agents:read")),
):
    rows = db.query(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "webhook_event_id": w.webhook_event_id,
                "event_type": w.event_type,
                "source": w.source,
                "idempotency_key": w.idempotency_key,
                "status": w.status,
                "payload": json.loads(w.payload_json or "{}"),
                "received_at": w.received_at.isoformat(),
            }
            for w in rows
        ]
    }


@webhooks_router.post("/scraper-completed")
async def webhook_scraper_completed(
    body: WebhookPayload,
    x_webhook_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if settings.n8n_webhook_secret and settings.n8n_webhook_secret != "CHANGE_ME_WEBHOOK_HMAC_SECRET":
        if x_webhook_secret != settings.n8n_webhook_secret:
            raise HTTPException(status_code=401, detail="Invalid webhook secret")

    idem = body.idempotency_key or f"wh:{uuid.uuid4()}"
    db.add(
        WebhookEvent(
            event_type="scraper.completed",
            source="n8n_or_scraper",
            idempotency_key=idem,
            payload_json=body.model_dump_json(),
            status="Accepted",
        )
    )
    enqueue_agent_event(
        db,
        source_agent_id="agent-scraper-monitoring",
        target_agent_id="agent-data-cleaning",
        event_type="data.ready",
        aggregate_type="Webhook",
        aggregate_id=body.scraper_id or idem,
        idempotency_key=f"data.ready:{idem}",
        payload={
            "scraper_id": body.scraper_id,
            "file_path": body.file_path,
            "output_format": body.output_format,
            **body.payload,
        },
    )
    db.commit()
    return {"accepted": True, "idempotency_key": idem}


@webhooks_router.post("/file-arrived")
async def webhook_file_arrived(body: WebhookPayload, db: Session = Depends(get_db)):
    if not body.file_path:
        raise HTTPException(status_code=400, detail="file_path required")
    from pathlib import Path

    file_basename = Path(body.file_path).name
    job = CleaningJob(
        job_id=str(uuid.uuid4()),
        job_name=f"FileArrival: {file_basename}",
        source_file_name=file_basename,
        source_file_path=body.file_path,
        source_format=body.output_format,
        status="Queued",
        config_json=json.dumps({"domain": "Hotel", "use_ai": True}),
        created_by="file_arrival_webhook",
    )
    db.add(job)
    db.commit()
    _, res = await agent_registry.execute_agent(
        "agent-data-cleaning",
        db,
        trigger_mode=TriggerMode.FILE_ARRIVAL,
        triggered_by="webhook",
        payload={"job_id": job.job_id, "domain": "Hotel"},
    )
    return {"job_id": job.job_id, "summary": res.summary}


@webhooks_router.post("/workflow-event")
def webhook_workflow_event(body: WebhookPayload, db: Session = Depends(get_db)):
    db.add(
        WebhookEvent(
            event_type="workflow.event",
            source="n8n",
            idempotency_key=body.idempotency_key,
            payload_json=body.model_dump_json(),
            status="Processed",
        )
    )
    db.commit()
    return {"received": True}


@admin_router.get("/ai-providers")
def list_ai_providers(db: Session = Depends(get_db), _user: User = Depends(require_permission("ai:configure"))):
    rows = db.query(AIProviderConfiguration).all()
    from app.security.crypto import decrypt_secret
    return {
        "items": [
            {
                "provider_config_id": r.provider_config_id,
                "provider_name": r.provider_name,
                "display_name": r.display_name,
                "base_url": r.base_url,
                "model_identifier": r.model_identifier,
                "api_key_masked": mask_secret(decrypt_secret(r.api_key_encrypted or "")),
                "is_default": r.is_default,
                "is_enabled": r.is_enabled,
                "daily_cost_limit_usd": float(r.daily_cost_limit_usd),
                "monthly_cost_limit_usd": float(r.monthly_cost_limit_usd),
            }
            for r in rows
        ]
    }


@admin_router.post("/ai-providers")
def create_ai_provider(
    body: AIProviderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai:configure")),
):
    if body.is_default:
        db.query(AIProviderConfiguration).update({"is_default": False})
    p = AIProviderConfiguration(
        provider_name=body.provider_name,
        display_name=body.display_name,
        base_url=body.base_url,
        model_identifier=body.model_identifier,
        api_key_encrypted=encrypt_secret(body.api_key or "") if body.api_key else None,
        is_default=body.is_default,
        is_enabled=body.is_enabled,
        daily_cost_limit_usd=body.daily_cost_limit_usd,
        monthly_cost_limit_usd=body.monthly_cost_limit_usd,
    )
    db.add(p)
    db.commit()
    record_audit_event(db, action="ai_provider.configured", resource_type="AIProviderConfiguration", resource_id=p.provider_config_id, user_id=user.user_id, username=user.username, details={"provider": body.provider_name, "model": body.model_identifier})
    return {"provider_config_id": p.provider_config_id}


@admin_router.get("/notifications")
def list_notification_configs(db: Session = Depends(get_db), _user: User = Depends(require_permission("notifications:configure"))):
    cfgs = db.query(NotificationConfiguration).all()
    hist = db.query(NotificationHistory).order_by(NotificationHistory.sent_at.desc()).limit(30).all()
    return {
        "configs": [
            {
                "notification_config_id": c.notification_config_id,
                "channel": c.channel,
                "name": c.name,
                "min_severity": c.min_severity,
                "cooldown_minutes": c.cooldown_minutes,
                "recipients": json.loads(c.recipients_json),
                "is_enabled": c.is_enabled,
            }
            for c in cfgs
        ],
        "history": [
            {
                "notification_id": h.notification_id,
                "event_type": h.event_type,
                "channel": h.channel,
                "severity": h.severity,
                "subject": h.subject,
                "delivery_status": h.delivery_status,
                "sent_at": h.sent_at.isoformat(),
            }
            for h in hist
        ],
    }


@admin_router.post("/notifications")
def create_notification_config(
    body: NotificationConfigCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("notifications:configure")),
):
    cfg = NotificationConfiguration(
        channel=body.channel,
        name=body.name,
        min_severity=body.min_severity,
        cooldown_minutes=body.cooldown_minutes,
        recipients_json=json.dumps(body.recipients),
        endpoint_encrypted=encrypt_secret(body.endpoint_secret) if body.endpoint_secret else None,
        is_enabled=body.is_enabled,
    )
    db.add(cfg)
    db.commit()
    record_audit_event(db, action="notification.configured", resource_type="NotificationConfiguration", resource_id=cfg.notification_config_id, user_id=user.user_id, username=user.username)
    return {"notification_config_id": cfg.notification_config_id}


@admin_router.get("/users")
def list_users(db: Session = Depends(get_db), _user: User = Depends(require_permission("users:read"))):
    users = db.query(User).all()
    return {
        "items": [
            {
                "user_id": u.user_id,
                "username": u.username,
                "email": u.email,
                "full_name": u.full_name,
                "is_active": u.is_active,
                "is_locked": u.is_locked,
                "roles": [r.role_name for r in u.roles],
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in users
        ]
    }


@admin_router.post("/users")
def create_user(body: CreateUserRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("users:write"))):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    u = User(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        is_active=True,
    )
    for rname in body.roles:
        role = db.query(Role).filter(Role.role_name == rname).first()
        if role:
            u.roles.append(role)
    db.add(u)
    db.commit()
    record_audit_event(db, action="user.created", resource_type="User", resource_id=u.user_id, user_id=user.user_id, username=user.username, details={"new_user": body.username})
    return {"user_id": u.user_id, "username": u.username}


@admin_router.get("/roles")
def list_roles(db: Session = Depends(get_db), _user: User = Depends(require_permission("users:read"))):
    roles = db.query(Role).all()
    return {"items": [{"role_id": r.role_id, "role_name": r.role_name, "description": r.description} for r in roles]}


@admin_router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("audit:read")),
):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "audit_id": a.audit_id,
                "username": a.username,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "correlation_id": a.correlation_id,
                "details": json.loads(a.details_json or "{}"),
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@admin_router.get("/settings")
def list_settings(db: Session = Depends(get_db), _user: User = Depends(require_permission("agents:read"))):
    rows = db.query(SystemSetting).order_by(SystemSetting.category.asc()).all()
    return {
        "items": [
            {
                "setting_key": s.setting_key,
                "setting_value": "****" if s.is_secret else s.setting_value,
                "category": s.category,
                "description": s.description,
            }
            for s in rows
        ]
    }


@admin_router.put("/settings/{setting_key}")
def update_setting(
    setting_key: str,
    body: SettingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("settings:write")),
):
    s = db.query(SystemSetting).filter(SystemSetting.setting_key == setting_key).first()
    if not s:
        raise HTTPException(status_code=404, detail="Setting not found")
    s.setting_value = body.setting_value
    s.updated_by = user.username
    db.commit()
    record_audit_event(db, action="setting.updated", resource_type="SystemSetting", resource_id=setting_key, user_id=user.user_id, username=user.username)
    return {"setting_key": setting_key, "setting_value": s.setting_value}


@admin_router.get("/system-health")
def get_system_health(db: Session = Depends(get_db), _user: User = Depends(require_permission("agents:read"))):
    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    events = db.query(AgentEvent).order_by(AgentEvent.created_at.desc()).limit(25).all()
    workflows = db.query(WorkflowConfiguration).all()
    return {
        "cpu_percent": cpu,
        "memory_percent": mem.percent,
        "memory_used_mb": round(mem.used / (1024 * 1024), 1),
        "disk_percent": disk.percent,
        "agent_events": [
            {
                "event_id": e.event_id,
                "source": e.source_agent_id,
                "target": e.target_agent_id,
                "event_type": e.event_type,
                "status": e.status,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "workflows": [
            {"workflow_id": w.workflow_id, "workflow_name": w.workflow_name, "trigger_type": w.trigger_type, "is_active": w.is_active}
            for w in workflows
        ],
    }
