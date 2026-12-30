"""Initial Expert Registry covering the 4 governance tiers for VentureOS M002/M004-R."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set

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

_CORE_BY_ID: Dict[str, ExpertDefinition] = {e.expert_id: e for e in INITIAL_EXPERTS}

# Report Creation Team (Tier 3) 8-specialist canonical spec for M004-R.
# VOS-010 domain specialists are explicitly tagged OPTIONAL_VOS_010 and activated
# dynamically per domain/risk flags so baseline M002 counts/assertions stay intact.
REPORT_SPECIALISTS: List[ExpertDefinition] = [
    ExpertDefinition(
        expert_id="business_strategy_specialist",
        display_name="Business Strategy Specialist",
        tier=3,
        role_key="business_strategy_specialist",
        capabilities=["business_model_structuring", "strategy_synthesis", "structured_markdown_authoring"],
        allowed_tools=["blackboard_read", "artifact_draft_write"],
        data_access="read_write_draft",
        authority_boundaries=["cannot_self_approve", "cannot_mutate_locked_facts", "cannot_set_phase_pass"],
        is_optional=True,
        activation_domains=["general", "saas", "marketplace", "consumer", "b2b", "retail", "xr"],
        status_tag="OPTIONAL_VOS_010",
    ),
    ExpertDefinition(
        expert_id="product_engineering_specialist",
        display_name="Product & Engineering Specialist",
        tier=3,
        role_key="product_engineering_specialist",
        capabilities=["technical_architecture_authoring", "product_blueprint_authoring"],
        allowed_tools=["blackboard_read", "artifact_draft_write"],
        data_access="read_write_draft",
        authority_boundaries=["cannot_self_approve", "cannot_mutate_locked_facts", "cannot_set_phase_pass"],
        is_optional=True,
        activation_domains=["technical", "software", "platform", "ai", "xr", "hardware", "saas"],
        status_tag="OPTIONAL_VOS_010",
    ),
    ExpertDefinition(
        expert_id="financial_specialist",
        display_name="Financial Specialist",
        tier=3,
        role_key="financial_specialist",
        capabilities=["unit_economics_structuring", "financial_assumption_mapping"],
        allowed_tools=["blackboard_read", "artifact_draft_write"],
        data_access="read_write_draft",
        authority_boundaries=[
            "cannot_fabricate_figures",
            "cannot_self_approve",
            "cannot_mutate_locked_facts",
            "cannot_set_phase_pass",
        ],
        is_optional=True,
        activation_domains=["financial", "fintech", "monetization", "pricing", "fundraising"],
        status_tag="OPTIONAL_VOS_010",
    ),
    ExpertDefinition(
        expert_id="legal_ip_specialist",
        display_name="Legal & IP Specialist",
        tier=3,
        role_key="legal_ip_specialist",
        capabilities=["legal_ip_flagging", "compliance_documentation"],
        allowed_tools=["blackboard_read", "artifact_draft_write"],
        data_access="read_write_draft",
        authority_boundaries=[
            "not_legal_advice_requires_counsel",
            "cannot_self_approve",
            "cannot_set_phase_pass",
        ],
        is_optional=True,
        activation_domains=["legal", "ip", "healthcare", "finance", "regulated"],
        activation_risk_flags=["regulated_data", "legal_review", "ip_sensitive", "privacy", "compliance"],
        status_tag="OPTIONAL_VOS_010",
    ),
    _CORE_BY_ID["document_planner"],
    _CORE_BY_ID["writer"],
    _CORE_BY_ID["editor"],
    ExpertDefinition(
        expert_id="internal_qa",
        display_name="Report Team Internal QA",
        tier=3,
        role_key="internal_qa",
        capabilities=["internal_qa_check", "fact_mutation_check"],
        allowed_tools=["blackboard_read", "artifact_read"],
        data_access="read_only",
        authority_boundaries=["cannot_override_independent_critic", "cannot_set_phase_pass"],
        is_optional=True,
        status_tag="OPTIONAL_VOS_010",
    ),
]

REPORT_SPECIALIST_IDS: List[str] = [e.expert_id for e in REPORT_SPECIALISTS]


def select_report_specialists(
    domains: Optional[Iterable[str]] = None,
    risk_flags: Optional[Iterable[str]] = None,
    phase: Optional[str] = None,
) -> List[ExpertDefinition]:
    """Dynamically select Report Creation Team specialists for a phase/domain/risk profile.

    Core production roles (`document_planner`, `writer`, `editor`, `internal_qa`) are
    always included. OPTIONAL VOS-010 domain specialists activate dynamically based on
    phase, venture domains, and risk flags.
    """
    norm_domains: Set[str] = {d.strip().lower() for d in (domains or []) if d and d.strip()}
    norm_flags: Set[str] = {f.strip().lower() for f in (risk_flags or []) if f and f.strip()}
    norm_phase = (phase or "").strip().lower()

    selected: List[ExpertDefinition] = []
    always_ids = {"document_planner", "writer", "editor", "internal_qa"}
    phase_defaults = {
        "phase_1": {"business_strategy_specialist"},
        "phase_2": {"business_strategy_specialist", "product_engineering_specialist"},
        "phase_3": {"product_engineering_specialist"},
    }
    active_phase_ids = phase_defaults.get(norm_phase, set())

    for spec in REPORT_SPECIALISTS:
        if spec.expert_id in always_ids or spec.expert_id in active_phase_ids:
            selected.append(spec)
            continue
        domain_match = bool(norm_domains.intersection(d.lower() for d in spec.activation_domains))
        flag_match = bool(norm_flags.intersection(f.lower() for f in spec.activation_risk_flags))
        if domain_match or flag_match:
            selected.append(spec)

    return selected


class ExpertRegistry:
    def __init__(
        self,
        experts: List[ExpertDefinition] | None = None,
        *,
        include_optional_specialists: bool = False,
    ) -> None:
        base = list(experts) if experts is not None else list(INITIAL_EXPERTS)
        if experts is None and include_optional_specialists:
            existing = {e.expert_id for e in base}
            for spec in REPORT_SPECIALISTS:
                if spec.expert_id not in existing:
                    base.append(spec)
        self._experts: Dict[str, ExpertDefinition] = {e.expert_id: e for e in base}

    @classmethod
    def with_report_specialists(cls) -> "ExpertRegistry":
        """Create an ExpertRegistry containing core experts plus all 8 REPORT_SPECIALISTS."""
        return cls(include_optional_specialists=True)

    def list_all(self) -> List[ExpertDefinition]:
        return [self._experts[k] for k in sorted(self._experts.keys())]

    def list_report_specialists(self) -> List[ExpertDefinition]:
        return list(REPORT_SPECIALISTS)

    def get(self, expert_id: str) -> ExpertDefinition | None:
        return self._experts.get(expert_id)

    def find_by_capability(self, capability: str) -> List[ExpertDefinition]:
        return [
            self._experts[k]
            for k in sorted(self._experts.keys())
            if capability in self._experts[k].capabilities
        ]
