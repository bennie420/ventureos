"""Typed team orchestration contracts with parent-child delegation lineage (M004 / M004-R)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from ventureos.schemas.models import utc_now_iso

ALLOWED_EXECUTIVE_PLANNERS = (
    "research_planner",
    "report_planner",
    "judge_orchestrator",
)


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
    artifact_sha256: Optional[str] = None
    target_specialist: Optional[str] = None
    defect_ids: List[str] = Field(default_factory=list)
    action: str = "REVISE"
    status: Optional[str] = None  # PASS_RECOMMENDED | REVISE | BLOCKED | FOUNDER_DECISION_REQUIRED


class ModelUsageRecord(BaseModel):
    project_id: str
    team_name: str
    role_key: str
    model_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    invocation_id: Optional[str] = None
    session_id: Optional[str] = None
    runtime_mode: Optional[str] = None
    timestamp: str = Field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# M004-R Structured ADK mode="task" Contracts & Blackboard Exchange Models
# ---------------------------------------------------------------------------


class SpecialistFinding(BaseModel):
    finding_id: str
    claim_id: Optional[str] = None
    specialist_role: str
    statement: str
    classification: str = "UNKNOWN"
    source_id: Optional[str] = None
    citation_id: Optional[str] = None
    passage_sha256: Optional[str] = None
    verbatim_quote: Optional[str] = None
    is_quantitative: bool = False
    confidence_note: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CriticDefect(BaseModel):
    defect_id: str
    code: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    message: str
    critic_role: str = "critic_orchestrator"
    target_team: Literal["research_team", "report_creation_team", "both"] = "report_creation_team"
    target_specialist: Optional[str] = None
    artifact_path: Optional[str] = None
    artifact_sha256: Optional[str] = None
    claim_id: Optional[str] = None
    remediation_hint: str = ""


class CriticVerdict(BaseModel):
    """Independent Critic verdict — NEVER carries phase PASS authority."""

    verdict_id: str
    status: Literal["PASS_RECOMMENDED", "REVISE", "BLOCKED", "FOUNDER_DECISION_REQUIRED"]
    artifact_sha256: str = Field(min_length=1)
    critic_role: str
    target_team: str
    defects: List[CriticDefect] = Field(default_factory=list)
    read_only_verified: bool = True
    model_id: str = "LOCAL_DETERMINISTIC"
    runtime_mode: str = "LOCAL_DETERMINISTIC"
    artifact_path: Optional[str] = None
    checked_artifacts: List[str] = Field(default_factory=list)
    attempt_number: int = 1
    summary: str = ""
    created_at: str = Field(default_factory=utc_now_iso)


class RemediationRoute(BaseModel):
    """Targeted routing decision for Critic defects (retry-capped)."""

    target_team: Literal["research_team", "report_creation_team", "both", "none"]
    target_specialist: Optional[str] = None
    defect_ids: List[str] = Field(default_factory=list)
    attempt: int = 1
    max_retries: int = 2
    action: Literal["PROCEED_TO_GATE", "REVISE", "BLOCKED", "FOUNDER_DECISION_REQUIRED"]
    reason: str = ""
    artifact_sha256: Optional[str] = None


class ExecutivePlan(BaseModel):
    """Tier 1 Executive delegation plan — delegates ONLY to team planners."""

    project_id: str
    phase: str
    objective: str
    delegated_planners: List[Literal["research_planner", "report_planner", "judge_orchestrator"]] = Field(
        default_factory=lambda: list(ALLOWED_EXECUTIVE_PLANNERS)
    )
    team_objectives: Dict[str, str] = Field(default_factory=dict)
    risk_flags: List[str] = Field(default_factory=list)
    requires_founder_decision: bool = False
    notes: str = ""

    @field_validator("delegated_planners")
    @classmethod
    def _validate_planners_only(cls, v: List[str]) -> List[str]:
        invalid = [p for p in v if p not in ALLOWED_EXECUTIVE_PLANNERS]
        if invalid:
            raise ValueError(
                f"Executive may only delegate to team planners {ALLOWED_EXECUTIVE_PLANNERS}, got: {invalid}"
            )
        return v


class ResearchWaveOutput(BaseModel):
    """Structured output of Wave 1 Research Team execution."""

    project_id: str
    phase: str
    findings: List[SpecialistFinding] = Field(default_factory=list)
    challenges: List[Dict[str, Any]] = Field(default_factory=list)
    citation_ids: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    active_specialists: List[str] = Field(default_factory=list)
    self_certified_verified: bool = False


class StructurePrepOutput(BaseModel):
    """Structured output of Wave 1 Report Structure Prep (NO factual claims pre-join)."""

    project_id: str
    phase: str
    planned_artifacts: List[str] = Field(default_factory=list)
    section_outline: Dict[str, List[str]] = Field(default_factory=dict)
    placeholders: List[str] = Field(default_factory=list)
    missing_inputs: List[str] = Field(default_factory=list)
    contains_factual_claims: bool = False


class GroundedDraftOutput(BaseModel):
    """Structured output of Wave 2 evidence-grounded drafting."""

    project_id: str
    phase: str
    artifacts: Dict[str, str] = Field(default_factory=dict)
    cited_claim_ids: List[str] = Field(default_factory=list)
    unknown_claim_ids: List[str] = Field(default_factory=list)
    citation_ids: List[str] = Field(default_factory=list)
    artifact_sha256_map: Dict[str, str] = Field(default_factory=dict)
    approval_status: Literal["DRAFT_PENDING_QA"] = "DRAFT_PENDING_QA"


class PhaseGateDecision(BaseModel):
    """Sole authoritative deterministic phase gate verdict from WorkflowEngine."""

    status: Literal["PASS", "BLOCKED"]
    phase: str
    artifact_sha256: str = ""
    deterministic_checks: Dict[str, bool] = Field(default_factory=dict)
    critic_verdict_status: Optional[str] = None
    blockers: List[str] = Field(default_factory=list)
    project_id: Optional[str] = None
    artifact_path: Optional[str] = None
    decided_at: str = Field(default_factory=utc_now_iso)
