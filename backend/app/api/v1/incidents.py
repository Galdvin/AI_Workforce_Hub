"""Incident Management API endpoints."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.scraper_monitoring.recovery import evaluate_recovery_policy
from app.core.database import get_db
from app.models.core import User
from app.models.scraper import ScraperIncident, ScraperMaster, ScraperRecoveryAttempt
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event
from app.services.scraper_control_service import start_approved_scraper

router = APIRouter(prefix="/incidents", tags=["Incidents"])


class AssignRequest(BaseModel):
    owner: str


class ResolveRequest(BaseModel):
    resolution_notes: str = "Resolved by operator"
    status: str = "Resolved"


@router.get("")
def list_incidents(
    status_filter: str | None = None,
    severity: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("incidents:read")),
):
    q = db.query(ScraperIncident)
    if status_filter:
        q = q.filter(ScraperIncident.status == status_filter)
    if severity:
        q = q.filter(ScraperIncident.severity == severity)
    total = q.count()
    rows = q.order_by(ScraperIncident.last_occurrence_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    scraper_names = {s.scraper_id: s.scraper_name for s in db.query(ScraperMaster).all()}
    return {
        "items": [
            {
                "incident_id": i.incident_id,
                "scraper_id": i.scraper_id,
                "scraper_name": scraper_names.get(i.scraper_id, "Unknown"),
                "title": i.title,
                "description": i.description,
                "error_category": i.error_category,
                "severity": i.severity,
                "status": i.status,
                "occurrence_count": i.occurrence_count,
                "assigned_owner": i.assigned_owner,
                "recovery_attempts": i.recovery_attempts,
                "first_occurrence_at": i.first_occurrence_at.isoformat(),
                "last_occurrence_at": i.last_occurrence_at.isoformat(),
                "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
            }
            for i in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{incident_id}")
def get_incident(incident_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("incidents:read"))):
    i = db.query(ScraperIncident).filter(ScraperIncident.incident_id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {
        "incident_id": i.incident_id,
        "scraper_id": i.scraper_id,
        "execution_id": i.execution_id,
        "title": i.title,
        "description": i.description,
        "error_category": i.error_category,
        "severity": i.severity,
        "status": i.status,
        "occurrence_count": i.occurrence_count,
        "supporting_evidence": json.loads(i.supporting_evidence_json or "{}"),
        "ai_analysis": json.loads(i.ai_analysis_json) if i.ai_analysis_json else None,
        "assigned_owner": i.assigned_owner,
        "recovery_attempts": i.recovery_attempts,
        "resolution_notes": i.resolution_notes,
        "first_occurrence_at": i.first_occurrence_at.isoformat(),
        "last_occurrence_at": i.last_occurrence_at.isoformat(),
        "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
    }


@router.post("/{incident_id}/acknowledge")
def acknowledge_incident(incident_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("incidents:manage"))):
    i = db.query(ScraperIncident).filter(ScraperIncident.incident_id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    i.status = "Acknowledged"
    db.commit()
    record_audit_event(db, action="incident.acknowledged", resource_type="ScraperIncident", resource_id=incident_id, user_id=user.user_id, username=user.username)
    return {"incident_id": incident_id, "status": i.status}


@router.post("/{incident_id}/assign")
def assign_incident(incident_id: str, body: AssignRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("incidents:manage"))):
    i = db.query(ScraperIncident).filter(ScraperIncident.incident_id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    i.assigned_owner = body.owner
    i.status = "Investigating"
    db.commit()
    record_audit_event(db, action="incident.assigned", resource_type="ScraperIncident", resource_id=incident_id, user_id=user.user_id, username=user.username, details={"owner": body.owner})
    return {"incident_id": incident_id, "assigned_owner": i.assigned_owner, "status": i.status}


@router.post("/{incident_id}/resolve")
def resolve_incident(incident_id: str, body: ResolveRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("incidents:manage"))):
    i = db.query(ScraperIncident).filter(ScraperIncident.incident_id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    i.status = body.status
    i.resolution_notes = body.resolution_notes
    i.resolved_at = datetime.now(timezone.utc)
    scraper = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == i.scraper_id).first()
    if scraper:
        scraper.current_status = "Healthy"
    db.commit()
    record_audit_event(db, action="incident.resolved", resource_type="ScraperIncident", resource_id=incident_id, user_id=user.user_id, username=user.username)
    return {"incident_id": incident_id, "status": i.status}


@router.post("/{incident_id}/retry")
def retry_incident_recovery(incident_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("incidents:manage"))):
    i = db.query(ScraperIncident).filter(ScraperIncident.incident_id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    scraper = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == i.scraper_id).first()
    if not scraper:
        raise HTTPException(status_code=404, detail="Scraper not found")

    policy = evaluate_recovery_policy(
        i.error_category,
        attempt_number=i.recovery_attempts + 1,
        retry_limit=scraper.retry_limit,
        restart_allowed=scraper.restart_allowed,
    )
    if not policy["should_retry"]:
        raise HTTPException(status_code=400, detail=policy["reason"])

    i.recovery_attempts += 1
    i.status = "Recovering"
    outcome = "Succeeded"
    notes = policy["reason"]
    if scraper.executable_path and scraper.execution_path:
        try:
            start_approved_scraper(db, scraper, user.username)
        except Exception as exc:
            outcome = "Failed"
            notes = str(exc)

    db.add(
        ScraperRecoveryAttempt(
            scraper_id=scraper.scraper_id,
            incident_id=i.incident_id,
            execution_id=i.execution_id,
            policy_action=policy["action"],
            attempt_number=i.recovery_attempts,
            delay_seconds=policy["delay_seconds"],
            outcome=outcome,
            notes=notes,
        )
    )
    db.commit()
    record_audit_event(db, action="incident.recovery_triggered", resource_type="ScraperIncident", resource_id=incident_id, user_id=user.user_id, username=user.username)
    return {"incident_id": incident_id, "attempt": i.recovery_attempts, "outcome": outcome, "notes": notes}
