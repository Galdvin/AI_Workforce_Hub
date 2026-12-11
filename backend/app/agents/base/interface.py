"""Common Agent Interface and execution context contract."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class TriggerMode(str, Enum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    API = "api"
    WEBHOOK = "webhook"
    FILE_ARRIVAL = "file_arrival"
    DB_EVENT = "db_event"
    AGENT_TO_AGENT = "agent_to_agent"


@dataclass
class AgentContext:
    execution_id: str
    correlation_id: str
    trigger_mode: TriggerMode
    triggered_by: str
    payload: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentExecutionResult:
    status: str  # Completed | Failed | Partial
    summary: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None
    ai_requests_count: int = 0
    ai_tokens_used: int = 0
    ai_estimated_cost_usd: float = 0.0
    events_to_emit: list[dict[str, Any]] = field(default_factory=list)


class BaseAgent(ABC):
    """Abstract base contract that every AI Workforce Hub agent must implement."""

    agent_id: str
    agent_name: str
    agent_type: str
    description: str
    version: str = "1.0.0"

    def input_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    def output_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    def default_retry_config(self) -> dict[str, Any]:
        return {"max_retries": 3, "backoff_seconds": 10, "exponential": True}

    def execution_permissions(self) -> list[str]:
        return ["agents:execute"]

    @abstractmethod
    async def execute(self, context: AgentContext, db: Any) -> AgentExecutionResult:
        """Execute the agent workload and return structured results."""

    @abstractmethod
    def health_check(self, db: Any) -> dict[str, Any]:
        """Return live agent health status, dependencies, and resource snapshot."""

    def metadata(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_type": self.agent_type,
            "description": self.description,
            "version": self.version,
            "input_schema": self.input_schema(),
            "output_schema": self.output_schema(),
            "retry_config": self.default_retry_config(),
            "execution_permissions": self.execution_permissions(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
