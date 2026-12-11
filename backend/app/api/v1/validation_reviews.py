"""Validation Rules & Human Review Queue API endpoints."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.data_cleaning.rules import evaluate_rule
from app.core.database import get_db
from app.models.cleaning import (
    CorrectionDictionary,
    DataReviewQueue,
    ValidationRule,
    ValidationRuleVersion,
)
from app.models.core import User
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event

validation_router = APIRouter(prefix="/validation", tags=["Validation Rules"])
reviews_router = APIRouter(prefix="/reviews", tags=["Review Queue"])


class RulePayload(BaseModel):
    rule_name: str
    rule_group: str = "General"
    domain: str = "General"
    target_column: str | None = None
    rule_type: str
    severity: str = "Warning"
    action: str = "FlagReview"
    rule_config: dict[str, Any] = {}
    is_active: bool = True


class RuleTestPayload(BaseModel):
    rule: RulePayload
    sample_rows: list[dict[str, Any]]


class ReviewEditPayload(BaseModel):
    approved_value: str
    add_to_dictionary: bool = False
    apply_to_similar: bool = False


class BulkApprovePayload(BaseModel):
    review_ids: list[str]


@validation_router.get("/rules")
def list_rules(db: Session = Depends(get_db), _user: User = Depends(require_permission("rules:read"))):
    rows = db.query(ValidationRule).order_by(ValidationRule.rule_group.asc(), ValidationRule.rule_name.asc()).all()
    return {
        "items": [
            {
                "rule_id": r.rule_id,
                "rule_name": r.rule_name,
                "rule_group": r.rule_group,
                "domain": r.domain,
                "target_column": r.target_column,
                "rule_type": r.rule_type,
                "severity": r.severity,
                "action": r.action,
                "rule_config": json.loads(r.rule_config_json),
                "current_version": r.current_version,
                "is_active": r.is_active,
            }
            for r in rows
        ]
    }


@validation_router.post("/rules")
def create_rule(
    body: RulePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("rules:write")),
):
    rule = ValidationRule(
        rule_name=body.rule_name,
        rule_group=body.rule_group,
        domain=body.domain,
        target_column=body.target_column,
        rule_type=body.rule_type,
        severity=body.severity,
        action=body.action,
        rule_config_json=json.dumps(body.rule_config),
        current_version=1,
        is_active=body.is_active,
        created_by=user.username,
    )
    db.add(rule)
    db.flush()
    db.add(
        ValidationRuleVersion(
            rule_id=rule.rule_id,
            version_number=1,
            rule_config_json=rule.rule_config_json,
            changed_by=user.username,
        )
    )
    db.commit()
    record_audit_event(db, action="rule.created", resource_type="ValidationRule", resource_id=rule.rule_id, user_id=user.user_id, username=user.username)
    return {"rule_id": rule.rule_id, "version": 1}


@validation_router.put("/rules/{rule_id}")
def update_rule(
    rule_id: str,
    body: RulePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("rules:write")),
):
    rule = db.query(ValidationRule).filter(ValidationRule.rule_id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Validation rule not found")
    rule.rule_name = body.rule_name
    rule.rule_group = body.rule_group
    rule.domain = body.domain
    rule.target_column = body.target_column
    rule.rule_type = body.rule_type
    rule.severity = body.severity
    rule.action = body.action
    rule.rule_config_json = json.dumps(body.rule_config)
    rule.is_active = body.is_active
    rule.current_version += 1
    db.add(
        ValidationRuleVersion(
            rule_id=rule.rule_id,
            version_number=rule.current_version,
            rule_config_json=rule.rule_config_json,
            changed_by=user.username,
        )
    )
    db.commit()
    record_audit_event(db, action="rule.updated", resource_type="ValidationRule", resource_id=rule.rule_id, user_id=user.user_id, username=user.username)
    return {"rule_id": rule.rule_id, "version": rule.current_version}


@validation_router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("rules:write"))):
    rule = db.query(ValidationRule).filter(ValidationRule.rule_id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Validation rule not found")
    db.delete(rule)
    db.commit()
    record_audit_event(db, action="rule.deleted", resource_type="ValidationRule", resource_id=rule_id, user_id=user.user_id, username=user.username)
    return {"deleted": True}


@validation_router.post("/test")
def test_rule(body: RuleTestPayload, _user: User = Depends(require_permission("rules:read"))):
    seen: dict[str, set[str]] = {}
    rule_dict = body.rule.model_dump()
    failures = []
    for idx, row in enumerate(body.sample_rows):
        res = evaluate_rule(rule_dict, row, idx, seen)
        if res:
            failures.append(res)
    return {"tested_rows": len(body.sample_rows), "failed_count": len(failures), "failures": failures}


@reviews_router.get("")
def list_reviews(
    status_filter: str = Query("Pending"),
    job_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("reviews:read")),
):
    q = db.query(DataReviewQueue)
    if status_filter != "All":
        q = q.filter(DataReviewQueue.review_status == status_filter)
    if job_id:
        q = q.filter(DataReviewQueue.job_id == job_id)
    total = q.count()
    rows = q.order_by(DataReviewQueue.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "review_id": r.review_id,
                "job_id": r.job_id,
                "row_index": r.row_index,
                "column_name": r.column_name,
                "original_value": r.original_value,
                "suggested_value": r.suggested_value,
                "approved_value": r.approved_value,
                "issue_category": r.issue_category,
                "correction_type": r.correction_type,
                "explanation": r.explanation,
                "confidence_estimate": r.confidence_estimate,
                "validation_status": r.validation_status,
                "has_critical_failure": r.has_critical_failure,
                "review_status": r.review_status,
                "model_provider": r.model_provider,
                "reviewed_by": r.reviewed_by,
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@reviews_router.post("/{review_id}/approve")
def approve_review(review_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("reviews:decide"))):
    item = db.query(DataReviewQueue).filter(DataReviewQueue.review_id == review_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Review item not found")
    item.approved_value = item.suggested_value
    item.review_status = "Approved"
    item.reviewed_by = user.username
    item.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    record_audit_event(db, action="review.approved", resource_type="DataReviewQueue", resource_id=review_id, user_id=user.user_id, username=user.username)
    return {"review_id": review_id, "review_status": "Approved"}


@reviews_router.post("/{review_id}/reject")
def reject_review(review_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("reviews:decide"))):
    item = db.query(DataReviewQueue).filter(DataReviewQueue.review_id == review_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Review item not found")
    item.review_status = "Rejected"
    item.reviewed_by = user.username
    item.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    record_audit_event(db, action="review.rejected", resource_type="DataReviewQueue", resource_id=review_id, user_id=user.user_id, username=user.username)
    return {"review_id": review_id, "review_status": "Rejected"}


@reviews_router.post("/{review_id}/edit")
def edit_and_approve_review(
    review_id: str,
    body: ReviewEditPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("reviews:decide")),
):
    item = db.query(DataReviewQueue).filter(DataReviewQueue.review_id == review_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Review item not found")
    item.approved_value = body.approved_value
    item.review_status = "Approved"
    item.reviewed_by = user.username
    item.reviewed_at = datetime.now(timezone.utc)

    similar_updated = 0
    if body.apply_to_similar and item.original_value:
        similars = (
            db.query(DataReviewQueue)
            .filter(
                DataReviewQueue.review_status == "Pending",
                DataReviewQueue.column_name == item.column_name,
                DataReviewQueue.original_value == item.original_value,
                DataReviewQueue.review_id != review_id,
            )
            .all()
        )
        for s in similars:
            s.approved_value = body.approved_value
            s.review_status = "Approved"
            s.reviewed_by = user.username
            s.reviewed_at = datetime.now(timezone.utc)
            similar_updated += 1

    if body.add_to_dictionary and item.original_value:
        db.add(
            CorrectionDictionary(
                domain="General",
                column_name=item.column_name,
                original_pattern=item.original_value,
                approved_replacement=body.approved_value,
                approved_by=user.username,
            )
        )

    db.commit()
    record_audit_event(
        db,
        action="review.edited_approved",
        resource_type="DataReviewQueue",
        resource_id=review_id,
        user_id=user.user_id,
        username=user.username,
        details={"similar_updated": similar_updated, "added_to_dict": body.add_to_dictionary},
    )
    return {"review_id": review_id, "review_status": "Approved", "similar_updated": similar_updated}


@reviews_router.post("/bulk-approve")
def bulk_approve_reviews(
    body: BulkApprovePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("reviews:decide")),
):
    items = db.query(DataReviewQueue).filter(DataReviewQueue.review_id.in_(body.review_ids)).all()
    approved = 0
    blocked_critical = 0
    for item in items:
        if item.has_critical_failure:
            blocked_critical += 1
            continue
        item.approved_value = item.suggested_value
        item.review_status = "Approved"
        item.reviewed_by = user.username
        item.reviewed_at = datetime.now(timezone.utc)
        approved += 1
    db.commit()
    record_audit_event(
        db,
        action="review.bulk_approve",
        resource_type="DataReviewQueue",
        user_id=user.user_id,
        username=user.username,
        details={"approved": approved, "blocked_critical": blocked_critical},
    )
    return {"approved": approved, "blocked_critical": blocked_critical}
