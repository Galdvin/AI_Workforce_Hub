"""Agent Registry & Execution API endpoints."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.base.interface import TriggerMode
from app.agents.base.registry import agent_registry
from app.core.database import get_db
from app.models.core import AgentExecution, AgentMaster, User
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/agents", tags=["Agents"])


class AgentExecuteRequest(BaseModel):
    trigger_mode: TriggerMode = TriggerMode.MANUAL
    payload: dict[str, Any] = {}
    config: dict[str, Any] = {}


@router.get("")
def list_agents(db: Session = Depends(get_db), _user: User = Depends(require_permission("agents:read"))):
    rows = db.query(AgentMaster).all()
    items = []
    for r in rows:
        live = agent_registry.get(r.agent_id)
        items.append({
            "agent_id": r.agent_id,
            "agent_name": r.agent_name,
            "agent_type": r.agent_type,
            "description": r.description,
            "version": r.version,
            "health_status": r.health_status,
            "execution_status": r.execution_status,
            "is_enabled": r.is_enabled,
            "last_heartbeat_at": r.last_heartbeat_at.isoformat() if r.last_heartbeat_at else None,
            "live_registered": live is not None,
        })
    return {"items": items, "total": len(items)}


@router.get("/{agent_id}")
def get_agent(agent_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("agents:read"))):
    r = db.query(AgentMaster).filter(AgentMaster.agent_id == agent_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Agent not found")
    return {
        "agent_id": r.agent_id,
        "agent_name": r.agent_name,
        "agent_type": r.agent_type,
        "description": r.description,
        "version": r.version,
        "health_status": r.health_status,
        "execution_status": r.execution_status,
        "is_enabled": r.is_enabled,
        "input_schema": json.loads(r.input_schema_json or "{}"),
        "output_schema": json.loads(r.output_schema_json or "{}"),
        "retry_config": json.loads(r.retry_config_json or "{}"),
        "execution_permissions": json.loads(r.execution_permissions_json or "[]"),
    }


@router.post("/{agent_id}/execute")
async def execute_agent(
    agent_id: str,
    body: AgentExecuteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("agents:execute")),
):
    try:
        exec_row, result = await agent_registry.execute_agent(
            agent_id,
            db,
            trigger_mode=body.trigger_mode,
            triggered_by=user.username,
            payload=body.payload,
            config=body.config,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="agent.execute",
        resource_type="AgentMaster",
        resource_id=agent_id,
        user_id=user.user_id,
        username=user.username,
        details={"execution_id": exec_row.execution_id, "status": result.status},
    )
    return {
        "execution_id": exec_row.execution_id,
        "status": result.status,
        "summary": result.summary,
        "duration_ms": exec_row.duration_ms,
    }


@router.get("/{agent_id}/health")
def get_agent_health(agent_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("agents:read"))):
    agent = agent_registry.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent.health_check(db)


@router.get("/{agent_id}/executions")
def get_agent_executions(
    agent_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("agents:read")),
):
    q = db.query(AgentExecution).filter(AgentExecution.agent_id == agent_id)
    total = q.count()
    rows = q.order_by(AgentExecution.started_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "execution_id": e.execution_id,
                "agent_id": e.agent_id,
                "trigger_mode": e.trigger_mode,
                "triggered_by": e.triggered_by,
                "correlation_id": e.correlation_id,
                "status": e.status,
                "duration_ms": e.duration_ms,
                "cpu_percent": e.cpu_percent,
                "memory_mb": e.memory_mb,
                "ai_requests_count": e.ai_requests_count,
                "ai_tokens_used": e.ai_tokens_used,
                "ai_estimated_cost_usd": float(e.ai_estimated_cost_usd or 0),
                "started_at": e.started_at.isoformat(),
                "completed_at": e.completed_at.isoformat() if e.completed_at else None,
            }
            for e in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
