"""Executable deterministic Skill Contracts (M003 v1.1)."""

from __future__ import annotations

import uuid
from typing import Any, Callable, Dict, List

from pydantic import BaseModel, Field

from ventureos.agents.base import GovernanceViolationError
from ventureos.skills.registry import SkillRegistry

EXECUTABLE_SKILLS = {
    "evidence_classification",
    "citation_validation",
    "document_planning",
    "fact_mutation_check",
    "artifact_quality_review",
    "scope_contract_validation",
}


class SkillExecutionRequest(BaseModel):
    project_id: str
    skill_id: str
    skill_version: str = "1.0.0"
    expert_role: str
    input_artifact_ids: List[str] = Field(default_factory=list)
    payload: Dict[str, Any] = Field(default_factory=dict)
    runtime_mode: str = "LOCAL_DETERMINISTIC"


class SkillExecutionResult(BaseModel):
    skill_id: str
    skill_version: str
    status: str  # PASS | FAIL | BLOCKED
    output_artifact_ids: List[str] = Field(default_factory=list)
    defects: List[str] = Field(default_factory=list)
    audit_event_id: str = Field(default_factory=lambda: f"EVT-{uuid.uuid4().hex[:12]}")


SkillHandler = Callable[[SkillExecutionRequest], SkillExecutionResult]


def _default_handler(req: SkillExecutionRequest) -> SkillExecutionResult:
    if req.payload.get("simulate_missing_output"):
        return SkillExecutionResult(
            skill_id=req.skill_id,
            skill_version=req.skill_version,
            status="FAIL",
            output_artifact_ids=[],
            defects=[f"Mandatory output missing for skill '{req.skill_id}'."],
        )
    out_ids = list(req.payload.get("output_artifact_ids", [f"{req.skill_id}:output"]))
    return SkillExecutionResult(
        skill_id=req.skill_id,
        skill_version=req.skill_version,
        status="PASS",
        output_artifact_ids=out_ids,
        defects=[],
    )


class SkillExecutor:
    """Validates registration, role authorization, inputs, outputs, and runs handlers."""

    def __init__(
        self,
        registry: SkillRegistry | None = None,
        handlers: Dict[str, SkillHandler] | None = None,
    ) -> None:
        self.registry = registry or SkillRegistry()
        self.handlers: Dict[str, SkillHandler] = handlers or {
            sid: _default_handler for sid in EXECUTABLE_SKILLS
        }

    def execute(self, request: SkillExecutionRequest) -> SkillExecutionResult:
        skill = self.registry.get(request.skill_id)
        if skill is None:
            raise ValueError(f"Unregistered skill: '{request.skill_id}'.")

        if not self.registry.authorize(request.skill_id, request.expert_role):
            raise GovernanceViolationError(
                f"Role '{request.expert_role}' is not authorized to execute skill '{request.skill_id}'."
            )

        handler = self.handlers.get(request.skill_id)
        if handler is None:
            return SkillExecutionResult(
                skill_id=request.skill_id,
                skill_version=skill.version,
                status="BLOCKED",
                defects=[f"Skill '{request.skill_id}' is registered but not executable in M003."],
            )

        result = handler(request)
        if result.status == "PASS" and not result.output_artifact_ids:
            return result.model_copy(
                update={
                    "status": "FAIL",
                    "defects": result.defects + ["Skill returned PASS without output_artifact_ids."],
                }
            )
        return result
