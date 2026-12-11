"""Incident Management with fingerprinting deduplication and MTTD/MTTR calculation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.scraper import IncidentOccurrence, ScraperIncident


def build_incident_fingerprint(scraper_id: str, error_category: str, title: str) -> str:
    raw = f"{scraper_id}|{error_category}|{title.strip().lower()[:120]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def upsert_incident(
    db: Session,
    *,
    scraper_id: str,
    execution_id: str | None,
    title: str,
    description: str,
    error_category: str,
    severity: str,
    evidence: dict[str, Any] | None = None,
    assigned_owner: str | None = None,
) -> tuple[ScraperIncident, bool]:
    """Create or deduplicate an open incident for the same scraper + error fingerprint."""
    fp = build_incident_fingerprint(scraper_id, error_category, title)
    existing = (
        db.query(ScraperIncident)
        .filter(
            ScraperIncident.scraper_id == scraper_id,
            ScraperIncident.fingerprint == fp,
            ScraperIncident.status.notin_(["Resolved", "Closed"]),
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.occurrence_count += 1
        existing.last_occurrence_at = now
        if execution_id:
            existing.execution_id = execution_id
        db.add(
            IncidentOccurrence(
                incident_id=existing.incident_id,
                execution_id=execution_id,
                evidence_excerpt=description[:2000],
            )
        )
        db.commit()
        return existing, True

    inc = ScraperIncident(
        scraper_id=scraper_id,
        execution_id=execution_id,
        fingerprint=fp,
        title=title[:250],
        description=description,
        error_category=error_category,
        severity=severity,
        status="Open",
        occurrence_count=1,
        supporting_evidence_json=json.dumps(evidence or {}, default=str),
        assigned_owner=assigned_owner,
        first_occurrence_at=now,
        last_occurrence_at=now,
        detected_at=now,
    )
    db.add(inc)
    db.flush()
    db.add(
        IncidentOccurrence(
            incident_id=inc.incident_id,
            execution_id=execution_id,
            evidence_excerpt=description[:2000],
        )
    )
    db.commit()
    return inc, False


def compute_mttr_mttd_minutes(db: Session) -> dict[str, float]:
    incidents = db.query(ScraperIncident).all()
    if not incidents:
        return {"mttd_minutes": 0.0, "mttr_minutes": 0.0}

    mttd_vals: list[float] = []
    mttr_vals: list[float] = []
    for inc in incidents:
        first = inc.first_occurrence_at
        det = inc.detected_at
        if first and det:
            mttd_vals.append(max(0.0, (det - first).total_seconds() / 60.0))
        if inc.resolved_at and det:
            mttr_vals.append(max(0.0, (inc.resolved_at - det).total_seconds() / 60.0))

    return {
        "mttd_minutes": round(sum(mttd_vals) / len(mttd_vals), 2) if mttd_vals else 0.0,
        "mttr_minutes": round(sum(mttr_vals) / len(mttr_vals), 2) if mttr_vals else 0.0,
    }
