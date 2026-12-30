"""Initial Skill Registry definitions for VentureOS Milestone 002."""

from __future__ import annotations

from typing import Dict, List

from ventureos.skills.models import SkillDefinition

INITIAL_SKILLS: List[SkillDefinition] = [
    SkillDefinition(
        skill_id="research_question_planning",
        purpose="Generate research requirements",
        required_inputs=["manifest_items", "venture_classification"],
        structured_outputs=["research_tasks"],
        compatible_expert_roles=["executive", "researcher"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071", "DOC-072"],
    ),
    SkillDefinition(
        skill_id="evidence_classification",
        purpose="Classify sourced, assumed, and unknown claims",
        required_inputs=["source_documents", "claims"],
        structured_outputs=["classified_claims"],
        compatible_expert_roles=["researcher"],
        evidence_requirements=["source_id_or_assumption_label"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071"],
    ),
    SkillDefinition(
        skill_id="opposing_view_analysis",
        purpose="Challenge research assumptions",
        required_inputs=["classified_claims"],
        structured_outputs=["opposing_challenges"],
        prerequisites=["evidence_classification"],
        compatible_expert_roles=["opposing_view"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-072"],
    ),
    SkillDefinition(
        skill_id="citation_validation",
        purpose="Verify citation bindings",
        required_inputs=["classified_claims", "citations"],
        structured_outputs=["citation_check_report"],
        prerequisites=["evidence_classification"],
        compatible_expert_roles=["fact_checker", "critic"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071"],
    ),
    SkillDefinition(
        skill_id="document_planning",
        purpose="Generate artifact requirements",
        required_inputs=["canonical_contract", "manifest_items"],
        structured_outputs=["artifact_plan"],
        compatible_expert_roles=["document_planner"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071", "DOC-072"],
    ),
    SkillDefinition(
        skill_id="fact_mutation_check",
        purpose="Protect locked facts",
        required_inputs=["draft_artifact", "locked_facts"],
        structured_outputs=["mutation_lock_report"],
        compatible_expert_roles=["editor"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071", "DOC-072"],
    ),
    SkillDefinition(
        skill_id="artifact_quality_review",
        purpose="Validate document quality",
        required_inputs=["artifacts", "citations"],
        structured_outputs=["critic_defects"],
        compatible_expert_roles=["critic"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071", "DOC-072"],
    ),
    SkillDefinition(
        skill_id="scope_contract_validation",
        purpose="Enforce required deliverables",
        required_inputs=["manifest_items", "canonical_contract"],
        structured_outputs=["scope_gate_result"],
        compatible_expert_roles=["critic"],
        activation_phases=["phase_0"],
        mapped_document_ids=["DOC-071", "DOC-072"],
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
