"""Initial Skill Registry definitions for VentureOS Milestone 002/M004-R."""

from __future__ import annotations

from typing import Dict, List

from ventureos.skills.models import SkillDefinition

# Canonical document IDs mapped across M004-R scope (phases 0-3).
# Phases 4-7 content generation remain intentionally outside M004-R.
PHASE_0_DOC_IDS = ["DOC-071", "DOC-072"]
PHASE_1_DOC_IDS = ["DOC-003", "DOC-005", "DOC-007", "DOC-008", "DOC-011", "DOC-012", "DOC-073", "DOC-079"]
PHASE_2_DOC_IDS = ["DOC-013", "DOC-014", "DOC-016", "DOC-017", "DOC-018"]
PHASE_3_DOC_IDS = ["DOC-024", "DOC-026", "DOC-030", "DOC-032", "DOC-033"]
PHASE_0_TO_3_DOC_IDS = PHASE_0_DOC_IDS + PHASE_1_DOC_IDS + PHASE_2_DOC_IDS + PHASE_3_DOC_IDS
PHASE_1_TO_3_DOC_IDS = PHASE_1_DOC_IDS + PHASE_2_DOC_IDS + PHASE_3_DOC_IDS

INITIAL_SKILLS: List[SkillDefinition] = [
    SkillDefinition(
        skill_id="research_question_planning",
        purpose="Generate research requirements",
        required_inputs=["manifest_items", "venture_classification"],
        structured_outputs=["research_tasks"],
        compatible_expert_roles=["executive", "researcher"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="evidence_classification",
        purpose="Classify sourced, assumed, and unknown claims",
        required_inputs=["source_documents", "claims"],
        structured_outputs=["classified_claims"],
        compatible_expert_roles=["researcher"],
        evidence_requirements=["source_id_or_assumption_label"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="opposing_view_analysis",
        purpose="Challenge research assumptions",
        required_inputs=["classified_claims"],
        structured_outputs=["opposing_challenges"],
        prerequisites=["evidence_classification"],
        compatible_expert_roles=["opposing_view"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=["DOC-072"] + PHASE_1_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="citation_validation",
        purpose="Verify citation bindings",
        required_inputs=["classified_claims", "citations"],
        structured_outputs=["citation_check_report"],
        prerequisites=["evidence_classification"],
        compatible_expert_roles=["fact_checker", "critic"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=["DOC-071"] + PHASE_1_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="document_planning",
        purpose="Generate artifact requirements",
        required_inputs=["canonical_contract", "manifest_items"],
        structured_outputs=["artifact_plan"],
        compatible_expert_roles=["document_planner"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="structured_markdown_authoring",
        purpose="Draft grounded Markdown deliverables strictly from verified Blackboard evidence and structure prep",
        required_inputs=["classified_claims", "citations", "artifact_plan"],
        structured_outputs=["draft_artifacts"],
        prerequisites=["document_planning"],
        compatible_expert_roles=["writer", "business_strategy_specialist"],
        evidence_requirements=["citation_id_or_unknown_assumed_label"],
        # Authorize across all phases via authorize(); phase activation starts at phase_1
        # to keep phase_0 M002 T-20 exact count (8) unmodified while enabling writer selection
        # in phases 1-3 (and on demand via required_capabilities in phase_0).
        activation_phases=["phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_1_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="fact_mutation_check",
        purpose="Protect locked facts",
        required_inputs=["draft_artifact", "locked_facts"],
        structured_outputs=["mutation_lock_report"],
        compatible_expert_roles=["editor", "internal_qa"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="artifact_quality_review",
        purpose="Validate document quality",
        required_inputs=["artifacts", "citations"],
        structured_outputs=["critic_defects"],
        compatible_expert_roles=["critic"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
    SkillDefinition(
        skill_id="scope_contract_validation",
        purpose="Enforce required deliverables",
        required_inputs=["manifest_items", "canonical_contract"],
        structured_outputs=["scope_gate_result"],
        compatible_expert_roles=["critic"],
        activation_phases=["phase_0", "phase_1", "phase_2", "phase_3"],
        mapped_document_ids=PHASE_0_TO_3_DOC_IDS,
    ),
]


class SkillRegistry:
    def __init__(self, skills: List[SkillDefinition] | None = None) -> None:
        self._skills: Dict[str, SkillDefinition] = {
            s.skill_id: s for s in (skills if skills is not None else INITIAL_SKILLS)
        }

    def list_all(self) -> List[SkillDefinition]:
        return [self._skills[k] for k in sorted(self._skills.keys())]

    def get(self, skill_id: str) -> SkillDefinition | None:
        return self._skills.get(skill_id)

    def authorize(self, skill_id: str, expert_role: str) -> bool:
        skill = self.get(skill_id)
        if skill is None:
            return False
        return expert_role in skill.compatible_expert_roles
