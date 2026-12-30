"""Deterministic Expert and Skill Resolver driven by active manifest items."""

from __future__ import annotations

from typing import List, Set

from ventureos.experts.models import (
    ExpertSelectionRecord,
    ResolutionPlan,
    SkillSelectionRecord,
)
from ventureos.experts.registry import ExpertRegistry
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    ManifestItem,
    SelectionValue,
)
from ventureos.skills.registry import SkillRegistry


def resolve_experts_and_skills(
    project_id: str,
    phase: str,
    manifest: List[ManifestItem],
    contract: CanonicalArtifactContract,
    expert_registry: ExpertRegistry | None = None,
    skill_registry: SkillRegistry | None = None,
    required_capabilities: List[str] | None = None,
) -> ResolutionPlan:
    """Deterministically select eligible experts and applicable skills for a phase.

    - Excluded (NOT_APPLICABLE / DEFERRED) documents do NOT activate unnecessary work.
    - Mandatory canonical deliverables for the phase are always preserved.
    - Missing mandatory capabilities are recorded and block execution.
    """
    exp_reg = expert_registry or ExpertRegistry()
    sk_reg = skill_registry or SkillRegistry()

    active_doc_ids: Set[str] = {
        m.document_id
        for m in manifest
        if m.applicability == SelectionValue.REQUIRED and (not m.phase or m.phase == phase)
    }
    # Always include canonical mandatory doc IDs for the requested phase
    for art in contract.artifacts:
        if art.phase == phase and art.required and not art.exclusion_allowed:
            active_doc_ids.update(art.mapped_document_ids)

    selected_skills: List[SkillSelectionRecord] = []
    skill_ids_selected: Set[str] = set()
    explanations: List[str] = []

    for skill in sk_reg.list_all():
        if phase not in skill.activation_phases:
            continue
        matched_docs = sorted(active_doc_ids.intersection(skill.mapped_document_ids))
        if matched_docs or not skill.mapped_document_ids:
            selected_skills.append(
                SkillSelectionRecord(
                    skill_id=skill.skill_id,
                    version=skill.version,
                    owner_role=skill.compatible_expert_roles[0]
                    if skill.compatible_expert_roles
                    else "unknown",
                    matched_documents=matched_docs,
                    reason=(
                        f"Activated for {phase}; matched active documents: {', '.join(matched_docs)}."
                        if matched_docs
                        else f"Activated for {phase} baseline governance."
                    ),
                )
            )
            skill_ids_selected.add(skill.skill_id)

    # Determine required capabilities
    caps_needed: List[str] = sorted(
        set(required_capabilities or [])
        | {"orchestration", "scope_contract_validation", "artifact_quality_review"}
        | skill_ids_selected
    )

    missing_caps: List[str] = []
    selected_experts: List[ExpertSelectionRecord] = []
    seen_experts: Set[str] = set()

    for cap in caps_needed:
        matches = exp_reg.find_by_capability(cap)
        if not matches:
            missing_caps.append(cap)
            explanations.append(f"MISSING mandatory capability: '{cap}'.")
            continue
        for exp in matches:
            if exp.expert_id not in seen_experts:
                seen_experts.add(exp.expert_id)
                selected_experts.append(
                    ExpertSelectionRecord(
                        expert_id=exp.expert_id,
                        version=exp.version,
                        tier=exp.tier,
                        role_key=exp.role_key,
                        matched_capabilities=[c for c in caps_needed if c in exp.capabilities],
                        reason=f"Selected deterministically for capability '{cap}' (tier {exp.tier}).",
                    )
                )

    selected_experts.sort(key=lambda e: (e.tier, e.expert_id))
    selected_skills.sort(key=lambda s: s.skill_id)

    return ResolutionPlan(
        project_id=project_id,
        phase=phase,
        selected_experts=selected_experts,
        selected_skills=selected_skills,
        missing_mandatory_capabilities=sorted(set(missing_caps)),
        explanations=explanations,
    )
