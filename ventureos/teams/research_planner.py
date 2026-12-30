"""Tier 2 — Research Team Planner orchestrating dynamic specialist workers (M004-R)."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Set

from pydantic import BaseModel, Field

from ventureos.agents.base import GovernanceViolationError
from ventureos.qa.evidence_gate import (
    DocumentReadiness,
    map_classification_to_maturity,
    map_maturity_to_classification,
    validate_evidence_package,
)
from ventureos.schemas.models import (
    AssumptionRecord,
    CitationRecord,
    ClaimRecord,
    EventRecord,
    VentureClassification,
)
from ventureos.teams.budget import BudgetLedger
from ventureos.teams.models import ResearchPackage, TeamAssignment, TeamDeliverable
from ventureos.teams.provenance import PassageBinding


class ResearchSpecialistSpec(BaseModel):
    role_key: str
    display_name: str
    description: str
    always_active: bool = False
    domains: List[str] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    skill_id: str = "evidence_classification"
    mode: str = "task"
    read_only: bool = False
    default_budget_tokens: int = 5000


RESEARCH_SPECIALISTS: Dict[str, ResearchSpecialistSpec] = {
    "market_researcher": ResearchSpecialistSpec(
        role_key="market_researcher",
        display_name="Market Researcher",
        description="Gathers sourced market demand, buyer persona, and adoption evidence.",
        always_active=True,
        domains=["market", "demand", "customer", "general_venture"],
        skill_id="evidence_classification",
        mode="task",
    ),
    "competitive_analyst": ResearchSpecialistSpec(
        role_key="competitive_analyst",
        display_name="Competitive Analyst",
        description="Maps direct/indirect competitors, substitutes, and differentiation gaps.",
        always_active=False,
        domains=["market", "competitive", "strategy", "b2b", "b2b2c", "saas", "xr", "retail", "general_venture"],
        skill_id="evidence_classification",
        mode="task",
    ),
    "technical_researcher": ResearchSpecialistSpec(
        role_key="technical_researcher",
        display_name="Technical Researcher",
        description="Evaluates architecture feasibility, integrations, hardware constraints, and dependencies.",
        always_active=False,
        domains=["software", "ai", "xr", "ar", "vr", "mr", "integrations", "hardware", "technical", "architecture"],
        skill_id="evidence_classification",
        mode="task",
    ),
    "financial_researcher": ResearchSpecialistSpec(
        role_key="financial_researcher",
        display_name="Financial Researcher",
        description="Gathers sourced pricing, unit-economics, cost structure, and funding benchmarks.",
        always_active=False,
        domains=["revenue_model", "pricing", "financial", "fundraising", "equity_funding", "grant_seeking", "unit_economics", "b2b2c"],
        skill_id="evidence_classification",
        mode="task",
    ),
    "regulatory_researcher": ResearchSpecialistSpec(
        role_key="regulatory_researcher",
        display_name="Regulatory & Compliance Researcher",
        description="Identifies privacy, regulated-data, licensing, and statutory compliance obligations.",
        always_active=False,
        domains=["regulated_data", "personal_data", "legal", "compliance", "privacy", "regulatory", "healthcare", "finance", "biometric"],
        risk_flags=["regulated_data", "personal_data", "privacy", "compliance", "legal_risk", "biometric", "hipaa", "gdpr", "ccpa"],
        skill_id="evidence_classification",
        mode="task",
    ),
    "opposing_view": ResearchSpecialistSpec(
        role_key="opposing_view",
        display_name="Opposing View Researcher",
        description="Produces independent counter-evidence, failure modes, and disconfirming challenges.",
        always_active=True,
        domains=["risk", "opposition", "general_venture"],
        skill_id="opposing_view_analysis",
        mode="single_turn",
    ),
    "fact_checker": ResearchSpecialistSpec(
        role_key="fact_checker",
        display_name="Fact Checker",
        description="Verifies verbatim passage bindings, source hashes, and citation lineage before handoff.",
        always_active=True,
        domains=["verification", "citations", "general_venture"],
        skill_id="citation_validation",
        mode="single_turn",
        read_only=True,
    ),
}

RESEARCH_WORKER_ROLES: List[str] = list(RESEARCH_SPECIALISTS.keys())


def select_specialists(
    classification: Optional[Any] = None,
    required_domains: Optional[Iterable[str]] = None,
    risk_flags: Optional[Iterable[str]] = None,
) -> List[str]:
    """Dynamically select active Research Team specialists from classification & risk flags.

    Always includes ``market_researcher``, ``opposing_view``, and ``fact_checker``.
    Activates ``competitive_analyst``, ``technical_researcher``, ``financial_researcher``,
    and ``regulatory_researcher`` based on venture types, flags, required domains, and risk flags.
    """
    active_domains: Set[str] = set()
    active_risks: Set[str] = set()

    if isinstance(classification, VentureClassification):
        active_domains.update(t.strip().lower() for t in classification.venture_types if t)
        active_domains.update(f.strip().lower() for f in classification.flags if f)
        active_risks.update(r.strip().lower() for r in classification.risk_flags if r)
    elif isinstance(classification, dict):
        active_domains.update(str(t).strip().lower() for t in classification.get("venture_types", []) if t)
        active_domains.update(str(f).strip().lower() for f in classification.get("flags", []) if f)
        active_risks.update(str(r).strip().lower() for r in classification.get("risk_flags", []) if r)
        # Treat regulated/compliance keys passed via domains symmetrically.
        active_domains.update(active_risks)

    if required_domains:
        active_domains.update(str(d).strip().lower() for d in required_domains if d)
    if risk_flags:
        norm_risks = {str(r).strip().lower() for r in risk_flags if r}
        active_risks.update(norm_risks)
        active_domains.update(norm_risks)

    selected: List[str] = []
    for role_key in RESEARCH_WORKER_ROLES:
        spec = RESEARCH_SPECIALISTS[role_key]
        if spec.always_active:
            selected.append(role_key)
            continue
        domain_match = bool(active_domains.intersection(d.lower() for d in spec.domains))
        risk_match = bool(active_risks.intersection(r.lower() for r in spec.risk_flags))
        if domain_match or risk_match:
            selected.append(role_key)
    return selected


def _estimate_deliverable_tokens(deliverable: TeamDeliverable) -> int:
    explicit = deliverable.outputs.get("tokens_used")
    if isinstance(explicit, int) and explicit >= 0:
        return explicit
    if deliverable.status != "COMPLETED" or not deliverable.outputs:
        return 0
    serialized = json.dumps(deliverable.outputs, sort_keys=True, default=str)
    return max(1, (len(serialized) + 3) // 4)


class ResearchTeamPlanner:
    tier = 2
    team_name = "research"

    def __init__(self, budget: BudgetLedger | None = None) -> None:
        self.budget = budget or BudgetLedger()

    def charge_worker(self, role_key: str, tokens: int) -> None:
        """Charge actual token consumption for a Research Team worker against ``self.budget``."""
        if tokens > 0:
            self.budget.charge(self.team_name, role_key, tokens)

    def decompose(
        self,
        executive_assignment: TeamAssignment,
        selected_roles: List[str] | None = None,
        *,
        classification: Optional[Any] = None,
        required_domains: Optional[Iterable[str]] = None,
        risk_flags: Optional[Iterable[str]] = None,
    ) -> List[TeamAssignment]:
        if executive_assignment.tier != 1:
            raise GovernanceViolationError(
                "ResearchTeamPlanner only accepts delegations from Tier 1 Executive."
            )
        if selected_roles is not None:
            roles = selected_roles
        elif classification is not None or required_domains is not None or risk_flags is not None:
            roles = select_specialists(
                classification=classification,
                required_domains=required_domains,
                risk_flags=risk_flags,
            )
        else:
            roles = RESEARCH_WORKER_ROLES

        children: List[TeamAssignment] = []
        for role in roles:
            if role not in RESEARCH_SPECIALISTS:
                raise GovernanceViolationError(f"Unknown or unauthorized research worker: '{role}'.")
            spec = RESEARCH_SPECIALISTS[role]
            child_id = f"{executive_assignment.task_id}:{role}"
            children.append(
                TeamAssignment(
                    task_id=child_id,
                    parent_task_id=executive_assignment.task_id,
                    project_id=executive_assignment.project_id,
                    tier=2,
                    team_name="research",
                    role_key=role,
                    objective=f"[{role}] {executive_assignment.objective}",
                    budget_cap_tokens=spec.default_budget_tokens,
                )
            )
            executive_assignment.child_task_ids.append(child_id)
        return children

    def consolidate(
        self,
        parent_assignment: TeamAssignment,
        worker_results: List[TeamDeliverable],
        passage_bindings: List[PassageBinding] | None = None,
        *,
        tokens_used: Optional[int] = None,
    ) -> ResearchPackage:
        findings: List[Dict[str, Any]] = []
        challenges: List[Dict[str, Any]] = []
        gaps: List[str] = []

        total_charged = 0
        for res in worker_results:
            if res.status != "COMPLETED":
                gaps.append(f"Worker '{res.role_key}' did not complete ({res.status}).")
                continue

            if res.outputs.get("self_certified_verified") is True:
                gaps.append(
                    f"Worker '{res.role_key}' attempted self-certification of VERIFIED; stripped."
                )

            worker_tokens = _estimate_deliverable_tokens(res)
            if tokens_used is None and worker_tokens > 0:
                self.charge_worker(res.role_key, worker_tokens)
                total_charged += worker_tokens

            cleaned_outputs = {
                k: v for k, v in res.outputs.items() if k != "self_certified_verified"
            }
            if res.role_key == "opposing_view":
                challenges.append({"role_key": res.role_key, **cleaned_outputs})
            else:
                findings.append({"role_key": res.role_key, **cleaned_outputs})

        if tokens_used is not None and tokens_used > 0:
            self.charge_worker("research_planner", tokens_used)
            total_charged += tokens_used

        return ResearchPackage(
            project_id=parent_assignment.project_id,
            parent_task_id=parent_assignment.task_id,
            findings=findings,
            challenges=challenges,
            passage_bindings=[b.model_dump() for b in (passage_bindings or [])],
            gaps=gaps,
            self_certified_verified=False,  # Team cannot self-certify VERIFIED
        )


def persist_evidence_package(
    db: Any,
    project_id: str,
    phase: str,
    package: ResearchPackage,
    *,
    known_source_sha256s: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Validate and idempotently persist a ResearchPackage into BlackboardDB.

    Persists:
    - Citations via ``db.save_citation_if_new()``
    - Claims via ``db.save_claim()`` (when supported by the BlackboardDB instance)
    - Assumptions via ``db.save_assumption()`` (for ``ASSUMED`` claims, when supported)

    Refuses packages that attempt ``self_certified_verified=True`` or contain
    fabricated citations / invalid passage bindings.
    """
    if package.self_certified_verified:
        raise GovernanceViolationError(
            "ResearchPackage with self_certified_verified=True cannot be persisted as verified evidence."
        )

    # First collect newly produced citations so intra-package checks match what is persisted,
    # while checking against existing DB citations if list_citations() exists.
    existing_cit_ids: Optional[Set[str]] = None
    if hasattr(db, "list_citations"):
        existing_cit_ids = {
            (c.citation_id if hasattr(c, "citation_id") else c["citation_id"])
            for c in db.list_citations(project_id)
        }

    citations_to_save: List[CitationRecord] = []
    binding_sha_by_claim: Dict[str, str] = {}
    for b in package.passage_bindings:
        if isinstance(b, dict) and b.get("claim_id") and b.get("passage_sha256"):
            binding_sha_by_claim[str(b["claim_id"])] = str(b["passage_sha256"])

    for finding in package.findings:
        if not isinstance(finding, dict):
            continue
        for raw_cit in finding.get("citations", []) or []:
            if isinstance(raw_cit, CitationRecord):
                citations_to_save.append(raw_cit)
            elif isinstance(raw_cit, dict) and raw_cit.get("citation_id") and raw_cit.get("claim_id"):
                cls = map_maturity_to_classification(
                    raw_cit.get("verification_status", "UNKNOWN"),
                    is_founder_input=bool(raw_cit.get("is_founder_input", False)),
                )
                citations_to_save.append(
                    CitationRecord(
                        citation_id=str(raw_cit["citation_id"]),
                        claim_id=str(raw_cit["claim_id"]),
                        source_type=str(raw_cit.get("source_type", "user_artifact")),
                        url_or_ref=str(raw_cit.get("url_or_ref", "")),
                        verification_status=map_classification_to_maturity(cls).value,
                        exact_note=str(raw_cit.get("exact_note", "")),
                    )
                )

    allowed_cit_ids: Optional[Set[str]] = None
    if existing_cit_ids is not None:
        allowed_cit_ids = set(existing_cit_ids) | {c.citation_id for c in citations_to_save}

    validation = validate_evidence_package(
        package,
        known_citation_ids=allowed_cit_ids,
        known_source_sha256s=known_source_sha256s,
    )
    if validation.readiness == DocumentReadiness.EVIDENCE_INCOMPLETE:
        return {
            "persisted": False,
            "citations_saved": 0,
            "claims_saved": 0,
            "assumptions_saved": 0,
            "validation": validation.model_dump(),
            "gaps": list(package.gaps),
        }

    citations_saved = 0
    for cit in citations_to_save:
        if hasattr(db, "save_citation_if_new"):
            db.save_citation_if_new(project_id, cit)
            citations_saved += 1
        elif hasattr(db, "save_citation"):
            db.save_citation(project_id, cit)
            citations_saved += 1

    claims_saved = 0
    assumptions_saved = 0
    can_save_claim = hasattr(db, "save_claim")
    can_save_assumption = hasattr(db, "save_assumption")

    for finding in package.findings:
        if not isinstance(finding, dict):
            continue
        raw_claims = finding.get("classified_claims") or finding.get("claims") or []
        if not raw_claims and finding.get("claim_id"):
            raw_claims = [finding]
        for rc in raw_claims:
            if not isinstance(rc, dict) or not rc.get("claim_id"):
                continue
            claim_id = str(rc["claim_id"])
            conflicts_with = list(rc.get("conflicts_with") or [])
            raw_cls = rc.get("classification") or rc.get("evidence_class") or "UNKNOWN"
            cls = map_maturity_to_classification(
                raw_cls,
                is_founder_input=bool(rc.get("is_founder_input", False)),
                is_conflicted=bool(conflicts_with) or str(raw_cls).strip().upper() == "CONFLICTED",
            )
            cids = list(rc.get("citation_ids") or [])
            cit_id = str(rc.get("citation_id") or (cids[0] if cids else "")) or None
            text = str(rc.get("text") or rc.get("statement") or rc.get("note") or "")
            source_ref = rc.get("source_ref") or rc.get("source_id")

            if can_save_claim:
                claim_rec = ClaimRecord(
                    project_id=project_id,
                    claim_id=claim_id,
                    phase=phase,
                    text=text,
                    classification=cls,
                    source_ref=source_ref,
                    citation_id=cit_id,
                    passage_sha256=binding_sha_by_claim.get(claim_id),
                    is_quantitative=bool(rc.get("is_quantitative", False)),
                    conflicts_with=conflicts_with,
                )
                db.save_claim(claim_rec)
                claims_saved += 1

            if can_save_assumption and cls.value == "ASSUMED":
                assumption_rec = AssumptionRecord(
                    project_id=project_id,
                    assumption_id=f"ASM-{claim_id}",
                    statement=text,
                    basis=str(rc.get("basis") or source_ref or "Unverified assumption"),
                    impact=str(rc.get("impact") or "TBD"),
                    validation_method=str(rc.get("validation_method") or "Primary source verification"),
                    owner=str(rc.get("owner") or finding.get("role_key") or "research"),
                    status="OPEN",
                )
                db.save_assumption(assumption_rec)
                assumptions_saved += 1

    if hasattr(db, "append_event"):
        db.append_event(
            EventRecord(
                project_id=project_id,
                actor="research_planner",
                action="EVIDENCE_PACKAGE_PERSISTED",
                payload={
                    "phase": phase,
                    "parent_task_id": package.parent_task_id,
                    "citations_saved": citations_saved,
                    "claims_saved": claims_saved,
                    "assumptions_saved": assumptions_saved,
                    "readiness": validation.readiness.value,
                    "self_certified_verified": False,
                },
            )
        )

    return {
        "persisted": True,
        "citations_saved": citations_saved,
        "claims_saved": claims_saved,
        "assumptions_saved": assumptions_saved,
        "validation": validation.model_dump(),
        "gaps": list(package.gaps),
    }
