"""Document-specific deterministic Expert Team & Skill Resolution (M003 v1.1)."""

from __future__ import annotations

from typing import Dict, List, Set

from pydantic import BaseModel, Field

from ventureos.experts.registry import ExpertRegistry
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    ManifestItem,
    SelectionValue,
)
from ventureos.skills.registry import SkillRegistry


class DocumentExecutionPlan(BaseModel):
    project_id: str
    document_id: str
    phase: str
    required_capabilities: List[str] = Field(default_factory=list)
    selected_expert_ids: List[str] = Field(default_factory=list)
    selected_skill_ids: List[str] = Field(default_factory=list)
    missing_capabilities: List[str] = Field(default_factory=list)
    selection_reasoning: Dict[str, str] = Field(default_factory=dict)


def build_document_execution_plan(
    project_id: str,
    document_id: str,
    phase: str,
    manifest: List[ManifestItem],
    contract: CanonicalArtifactContract,
    expert_registry: ExpertRegistry | None = None,
    skill_registry: SkillRegistry | None = None,
    extra_required_capabilities: List[str] | None = None,
) -> DocumentExecutionPlan:
    """Deterministically resolve experts and skills for one document.

    Does not hardcode document-specific agent assignments inside the Workflow Engine.
    """
    exp_reg = expert_registry or ExpertRegistry()
    sk_reg = skill_registry or SkillRegistry()

    manifest_by_id = {m.document_id: m for m in manifest}
    item = manifest_by_id.get(document_id)

    mandatory_ids: Set[str] = set()
    for art in contract.artifacts:
        if art.required and not art.exclusion_allowed:
            mandatory_ids.update(art.mapped_document_ids)

    is_active = (
        document_id in mandatory_ids
        or (item is not None and item.applicability == SelectionValue.REQUIRED)
    )

    if not is_active:
        return DocumentExecutionPlan(
            project_id=project_id,
            document_id=document_id,
            phase=phase,
            selection_reasoning={
                "status": "SKIPPED_NOT_ACTIVE",
                "reason": "Document is not REQUIRED in manifest or canonical contract.",
            },
        )

    matched_skills: List[str] = []
    reasoning: Dict[str, str] = {}
    for skill in sk_reg.list_all():
        if phase in skill.activation_phases or (
            phase in ("phase_1", "phase_2", "phase_3")
            and skill.skill_id
            in {
                "evidence_classification",
                "citation_validation",
                "document_planning",
                "fact_mutation_check",
                "artifact_quality_review",
                "scope_contract_validation",
            }
        ):
            matched_skills.append(skill.skill_id)
            reasoning[skill.skill_id] = f"Selected skill {skill.skill_id}@{skill.version} for {phase}."

    required_caps = sorted(
        set(extra_required_capabilities or [])
        | set(matched_skills)
        | {"orchestration"}
    )

    selected_experts: List[str] = []
    missing_caps: List[str] = []
    seen_exp: Set[str] = set()
    for cap in required_caps:
        matches = exp_reg.find_by_capability(cap)
        if not matches:
            missing_caps.append(cap)
            reasoning[cap] = f"MISSING mandatory capability '{cap}'."
            continue
        for exp in matches:
            if exp.expert_id not in seen_exp:
                seen_exp.add(exp.expert_id)
                selected_experts.append(exp.expert_id)
                reasoning[exp.expert_id] = f"Matched capability '{cap}' (tier {exp.tier})."

    return DocumentExecutionPlan(
        project_id=project_id,
        document_id=document_id,
        phase=phase,
        required_capabilities=required_caps,
        selected_expert_ids=sorted(selected_experts),
        selected_skill_ids=sorted(set(matched_skills)),
        missing_capabilities=sorted(set(missing_caps)),
        selection_reasoning=reasoning,
    )
