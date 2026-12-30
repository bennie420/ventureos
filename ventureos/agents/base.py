"""Typed AgentAdapter protocol and handoff models (Runtime Option A)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Protocol

from pydantic import BaseModel, Field

from ventureos.schemas.models import utc_now_iso


class GovernanceViolationError(PermissionError):
    """Raised when an agent attempts an unauthorized action or governance bypass."""


class AgentTask(BaseModel):
    task_id: str
    project_id: str
    phase: str
    role_key: str
    expert_id: str
    skill_id: Optional[str] = None
    deliverable: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = ""
    created_at: str = Field(default_factory=utc_now_iso)

    def compute_idempotency_key(self) -> str:
        raw = json.dumps(
            {
                "project_id": self.project_id,
                "phase": self.phase,
                "deliverable": self.deliverable,
                "inputs": self.inputs,
            },
            sort_keys=True,
            default=str,
        ).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()


class AgentResult(BaseModel):
    task_id: str
    expert_id: str
    role_key: str
    skill_id: Optional[str] = None
    skill_version: str = "1.0.0"
    runtime_mode: str = "LOCAL_DETERMINISTIC"
    status: str = "COMPLETED"  # COMPLETED | REVISE | BLOCKED | FOUNDER_DECISION_REQUIRED
    outputs: Dict[str, Any] = Field(default_factory=dict)
    defects: List[Dict[str, Any]] = Field(default_factory=list)
    completed_at: str = Field(default_factory=utc_now_iso)


class HandoffRecord(BaseModel):
    project_id: str
    phase: str
    from_role: str
    to_role: str
    task_id: str
    artifact_ref: Optional[str] = None
    notes: str = ""
    timestamp: str = Field(default_factory=utc_now_iso)


class AgentAdapter(Protocol):
    role_key: str
    expert_id: str
    runtime_mode: str

    def execute(self, task: AgentTask) -> AgentResult: ...
