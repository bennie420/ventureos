"""Initial Expert Registry covering the 4 governance tiers for VentureOS M002."""

from __future__ import annotations

from typing import Dict, List

from ventureos.experts.models import ExpertDefinition

INITIAL_EXPERTS: List[ExpertDefinition] = [
    ExpertDefinition(
        expert_id="executive_director",
        display_name="Executive Director",
        tier=1,
        role_key="executive",
        capabilities=["orchestration", "task_delegation", "founder_gate_enforcement"],
        allowed_tools=["blackboard_read", "task_dispatch"],
        data_access="orchestrate",
        authority_boundaries=["cannot_draft_prose", "cannot_set_phase_pass"],
    ),
    ExpertDefinition(
        expert_id="researcher",
        display_name="Researcher",
        tier=2,
        role_key="researcher",
        capabilities=["research_question_planning", "evidence_classification", "citation_capture"],
        allowed_tools=["blackboard_read", "citations_append"],
        data_access="read_write_ledger",
        authority_boundaries=["cannot_fabricate_citations", "cannot_set_phase_pass"],
    ),
    ExpertDefinition(
        expert_id="opposing_view",
        display_name="Opposing View Specialist",
        tier=2,
        role_key="opposing_view",
        capabilities=["opposing_view_analysis", "assumption_challenge"],
        allowed_tools=["blackboard_read", "findings_append"],
        data_access="read_write_ledger",
        authority_boundaries=["cannot_delete_primary_findings", "cannot_set_phase_pass"],
    ),
    ExpertDefinition(
        expert_id="fact_checker",
        display_name="Fact Checker Specialist",
        tier=2,
        role_key="fact_checker",
        capabilities=["citation_validation", "evidence_verification"],
        allowed_tools=["blackboard_read", "citations_read"],
        data_access="read_only",
        authority_boundaries=["cannot_fabricate_citations", "cannot_set_phase_pass"],
    ),
    ExpertDefinition(
        expert_id="document_planner",
        display_name="Document Planner",
        tier=3,
        role_key="document_planner",
        capabilities=["document_planning", "artifact_requirement_mapping"],
        allowed_tools=["blackboard_read", "registry_read"],
        data_access="read_only",
        authority_boundaries=["cannot_drop_canonical_outputs", "cannot_set_phase_pass"],
    ),
    ExpertDefinition(
        expert_id="writer",
        display_name="Writer",
        tier=3,
        role_key="writer",
        capabilities=["phase_0_drafting", "structured_markdown_authoring"],
        allowed_tools=["blackboard_read", "artifact_draft_write"],
        data_access="read_write_draft",
        authority_boundaries=["cannot_self_approve", "cannot_mutate_locked_facts"],
    ),
    ExpertDefinition(
        expert_id="editor",
        display_name="Editor",
        tier=3,
        role_key="editor",
        capabilities=["fact_mutation_check", "formatting_harmonization"],
        allowed_tools=["blackboard_read", "artifact_draft_edit"],
        data_access="read_write_draft",
        authority_boundaries=["cannot_alter_locked_numbers", "cannot_alter_citation_bindings"],
    ),
    ExpertDefinition(
        expert_id="independent_critic",
        display_name="Independent Critic",
        tier=4,
        role_key="critic",
        capabilities=["artifact_quality_review", "scope_contract_validation", "governance_audit"],
        allowed_tools=["blackboard_read", "artifact_read"],
        data_access="read_only",
        authority_boundaries=["read_only_no_mutation", "cannot_set_phase_pass"],
    ),
]


class ExpertRegistry:
    def __init__(self, experts: List[ExpertDefinition] | None = None) -> None:
        self._experts: Dict[str, ExpertDefinition] = {
            e.expert_id: e for e in (experts if experts is not None else INITIAL_EXPERTS)
        }

    def list_all(self) -> List[ExpertDefinition]:
        return [self._experts[k] for k in sorted(self._experts.keys())]

    def get(self, expert_id: str) -> ExpertDefinition | None:
        return self._experts.get(expert_id)

    def find_by_capability(self, capability: str) -> List[ExpertDefinition]:
        return [
            self._experts[k]
            for k in sorted(self._experts.keys())
            if capability in self._experts[k].capabilities
        ]
