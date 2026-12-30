"""Pydantic models for Expert Definitions and resolved activation plans."""

from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class ExpertDefinition(BaseModel):
    expert_id: str
    display_name: str
    version: str = "1.0.0"
    tier: int  # 1, 2, 3, or 4
    role_key: str  # executive, researcher, opposing_view, fact_checker, etc.
    capabilities: List[str] = Field(default_factory=list)
    allowed_tools: List[str] = Field(default_factory=list)
    data_access: str = "read_only"  # read_only | read_write_draft | read_write_ledger | orchestrate
    authority_boundaries: List[str] = Field(default_factory=list)
    input_contract: str = "AgentTask"
    output_contract: str = "AgentResult"
    implementation_mode: str = "LOCAL_DETERMINISTIC"
    is_optional: bool = False
    activation_domains: List[str] = Field(default_factory=list)
    activation_risk_flags: List[str] = Field(default_factory=list)
    status_tag: str = "CORE"  # CORE | OPTIONAL_VOS_010


class ExpertSelectionRecord(BaseModel):
    expert_id: str
    version: str
    tier: int
    role_key: str
    matched_capabilities: List[str] = Field(default_factory=list)
    reason: str


class SkillSelectionRecord(BaseModel):
    skill_id: str
    version: str
    owner_role: str
    matched_documents: List[str] = Field(default_factory=list)
    reason: str


class ResolutionPlan(BaseModel):
    project_id: str
    phase: str
    selected_experts: List[ExpertSelectionRecord] = Field(default_factory=list)
    selected_skills: List[SkillSelectionRecord] = Field(default_factory=list)
    missing_mandatory_capabilities: List[str] = Field(default_factory=list)
    explanations: List[str] = Field(default_factory=list)
