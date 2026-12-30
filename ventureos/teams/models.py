"""Typed team orchestration contracts with parent-child delegation lineage (M004 v1.1)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ventureos.schemas.models import utc_now_iso


class TeamAssignment(BaseModel):
    task_id: str
    parent_task_id: Optional[str] = None
    child_task_ids: List[str] = Field(default_factory=list)
    project_id: str
    tier: int  # 1, 2, 3, or 4
    team_name: str  # executive | research | document | critic
    role_key: str
    objective: str
    budget_cap_tokens: int = 10000
    status: str = "ASSIGNED"  # ASSIGNED | COMPLETED | FAILED | BLOCKED
    created_at: str = Field(default_factory=utc_now_iso)


class TeamDeliverable(BaseModel):
    task_id: str
    parent_task_id: Optional[str] = None
    team_name: str
    role_key: str
    status: str = "COMPLETED"
    outputs: Dict[str, Any] = Field(default_factory=dict)
    defects: List[Dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
    completed_at: str = Field(default_factory=utc_now_iso)


class ResearchPackage(BaseModel):
    project_id: str
    parent_task_id: str
    findings: List[Dict[str, Any]] = Field(default_factory=list)
    challenges: List[Dict[str, Any]] = Field(default_factory=list)
    passage_bindings: List[Dict[str, Any]] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    self_certified_verified: bool = False  # Must always remain False


class CriticRoutingOrder(BaseModel):
    project_id: str
    critic_task_id: str
    target_team_planner: str
    target_task_id: str
    defects: List[Dict[str, Any]] = Field(default_factory=list)
    attempt_number: int = 1
    max_retries: int = 2


class ModelUsageRecord(BaseModel):
    project_id: str
    team_name: str
    role_key: str
    model_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    timestamp: str = Field(default_factory=utc_now_iso)
