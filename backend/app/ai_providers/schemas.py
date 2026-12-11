"""Strict Pydantic schemas for AI Provider Gateway requests and validated responses."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class AICleaningSuggestion(BaseModel):
    record_id: str
    column_name: str
    original_value: str
    suggested_value: str
    detected_language: str = "en"
    issue_category: str
    correction_type: str
    explanation: str
    confidence_estimate: float = Field(ge=0.0, le=1.0)
    review_required: bool = True
    model_provider: str
    model_identifier: str

    @field_validator("confidence_estimate")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return round(max(0.0, min(1.0, float(v))), 4)


class AIRootCauseAnalysis(BaseModel):
    incident_summary: str
    error_category: str
    possible_root_cause: str
    supporting_evidence: list[str] = Field(default_factory=list)
    observed_facts: list[str] = Field(default_factory=list)
    inferred_causes: list[str] = Field(default_factory=list)
    severity: str = "Medium"
    business_impact: str = ""
    recommended_resolution: str
    suggested_preventive_action: str = ""
    confidence_estimate: float = Field(ge=0.0, le=1.0, default=0.5)
    manual_intervention_required: bool = True
    retry_appropriate: bool = False
    suggested_selector_fix: Optional[str] = None
    model_provider: str = ""
    model_identifier: str = ""
