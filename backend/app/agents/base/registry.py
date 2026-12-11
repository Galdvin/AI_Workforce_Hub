"""Centralized Agent Registry and execution dispatcher."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import psutil
from sqlalchemy.orm import Session

from app.agents.base.interface import AgentContext, AgentExecutionResult, BaseAgent, TriggerMode
from app.core.logging import correlation_id_ctx, get_logger
from app.models.core import AgentExecution, AgentMaster

logger = get_logger(__name__)


class AgentRegistry:
    """Thread-safe in-memory registry synced with AgentMaster DB records."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        self._agents[agent.agent_id] = agent
        logger.info("Registered agent module", extra={"agent_id": agent.agent_id, "event_type": "agent.registered"})

    def get(self, agent_id: str) -> BaseAgent | None:
        return self._agents.get(agent_id)

    def list_agents(self) -> list[BaseAgent]:
        return list(self._agents.values())

    def sync_to_database(self, db: Session) -> None:
        for agent in self._agents.values():
            record = db.query(AgentMaster).filter(AgentMaster.agent_id == agent.agent_id).first()
            if not record:
                record = AgentMaster(
                    agent_id=agent.agent_id,
                    agent_name=agent.agent_name,
                    agent_type=agent.agent_type,
                    description=agent.description,
                    version=agent.version,
                    input_schema_json=json.dumps(agent.input_schema()),
                    output_schema_json=json.dumps(agent.output_schema()),
                    execution_permissions_json=json.dumps(agent.execution_permissions()),
                    retry_config_json=json.dumps(agent.default_retry_config()),
                    health_status="Healthy",
                    execution_status="Idle",
                    is_enabled=True,
                )
                db.add(record)
            else:
                record.agent_name = agent.agent_name
                record.description = agent.description
                record.version = agent.version
                record.input_schema_json = json.dumps(agent.input_schema())
                record.output_schema_json = json.dumps(agent.output_schema())
        db.commit()

    async def execute_agent(
        self,
        agent_id: str,
        db: Session,
        trigger_mode: TriggerMode,
        triggered_by: str,
        payload: dict[str, Any] | None = None,
        config: dict[str, Any] | None = None,
    ) -> tuple[AgentExecution, AgentExecutionResult]:
        agent = self.get(agent_id)
        if not agent:
            raise KeyError(f"Agent '{agent_id}' is not registered.")

        master = db.query(AgentMaster).filter(AgentMaster.agent_id == agent_id).first()
        if master and not master.is_enabled:
            raise RuntimeError(f"Agent '{agent_id}' is currently disabled.")

        execution_id = str(uuid.uuid4())
        corr_id = correlation_id_ctx.get()
        if corr_id == "-":
            corr_id = str(uuid.uuid4())

        exec_row = AgentExecution(
            execution_id=execution_id,
            agent_id=agent_id,
            trigger_mode=trigger_mode.value,
            triggered_by=triggered_by,
            correlation_id=corr_id,
            status="Running",
            input_payload_json=json.dumps(payload or {}, default=str),
            started_at=datetime.now(timezone.utc),
        )
        db.add(exec_row)
        if master:
            master.execution_status = "Running"
            master.last_heartbeat_at = datetime.now(timezone.utc)
        db.commit()

        start_ts = time.perf_counter()
        proc = psutil.Process()
        ctx = AgentContext(
            execution_id=execution_id,
            correlation_id=corr_id,
            trigger_mode=trigger_mode,
            triggered_by=triggered_by,
            payload=payload or {},
            config=config or {},
        )

        try:
            result = await agent.execute(ctx, db)
            duration_ms = int((time.perf_counter() - start_ts) * 1000)
            exec_row.status = result.status
            exec_row.output_summary_json = json.dumps(result.summary, default=str)
            exec_row.error_message = result.error_message
            exec_row.ai_requests_count = result.ai_requests_count
            exec_row.ai_tokens_used = result.ai_tokens_used
            exec_row.ai_estimated_cost_usd = result.ai_estimated_cost_usd
            exec_row.cpu_percent = proc.cpu_percent(interval=None)
            exec_row.memory_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
            exec_row.completed_at = datetime.now(timezone.utc)
            exec_row.duration_ms = duration_ms
            if master:
                master.execution_status = "Idle"
                master.health_status = "Healthy" if result.status != "Failed" else "Warning"
                master.last_heartbeat_at = datetime.now(timezone.utc)
            db.commit()
            return exec_row, result
        except Exception as exc:
            duration_ms = int((time.perf_counter() - start_ts) * 1000)
            exec_row.status = "Failed"
            exec_row.error_message = str(exc)
            exec_row.completed_at = datetime.now(timezone.utc)
            exec_row.duration_ms = duration_ms
            if master:
                master.execution_status = "Idle"
                master.health_status = "Warning"
            db.commit()
            logger.exception("Agent execution failed", extra={"agent_id": agent_id, "execution_id": execution_id})
            raise


agent_registry = AgentRegistry()
