"""Tier 2 — Research Team Planner orchestrating specialist workers (M004 v1.1)."""

from __future__ import annotations

from typing import Dict, List

from ventureos.agents.base import GovernanceViolationError
from ventureos.teams.budget import BudgetLedger
from ventureos.teams.models import ResearchPackage, TeamAssignment, TeamDeliverable
from ventureos.teams.provenance import CuratedSource, PassageBinding

RESEARCH_WORKER_ROLES = [
    "market_researcher",
    "competitive_analyst",
    "technical_researcher",
    "financial_researcher",
    "regulatory_researcher",
    "opposing_view",
    "fact_checker",
]


class ResearchTeamPlanner:
    tier = 2
    team_name = "research"

    def __init__(self, budget: BudgetLedger | None = None) -> None:
        self.budget = budget or BudgetLedger()

    def decompose(
        self,
        executive_assignment: TeamAssignment,
        selected_roles: List[str] | None = None,
    ) -> List[TeamAssignment]:
        if executive_assignment.tier != 1:
            raise GovernanceViolationError(
                "ResearchTeamPlanner only accepts delegations from Tier 1 Executive."
            )
        roles = selected_roles or RESEARCH_WORKER_ROLES
        children: List[TeamAssignment] = []
        for role in roles:
            if role not in RESEARCH_WORKER_ROLES:
                raise GovernanceViolationError(f"Unknown or unauthorized research worker: '{role}'.")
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
                    budget_cap_tokens=5000,
                )
            )
            executive_assignment.child_task_ids.append(child_id)
        return children

    def consolidate(
        self,
        parent_assignment: TeamAssignment,
        worker_results: List[TeamDeliverable],
        passage_bindings: List[PassageBinding] | None = None,
    ) -> ResearchPackage:
        findings: List[Dict] = []
        challenges: List[Dict] = []
        gaps: List[str] = []

        for res in worker_results:
            if res.status != "COMPLETED":
                gaps.append(f"Worker '{res.role_key}' did not complete ({res.status}).")
                continue
            if res.role_key == "opposing_view":
                challenges.append({"role_key": res.role_key, **res.outputs})
            else:
                findings.append({"role_key": res.role_key, **res.outputs})

        return ResearchPackage(
            project_id=parent_assignment.project_id,
            parent_task_id=parent_assignment.task_id,
            findings=findings,
            challenges=challenges,
            passage_bindings=[b.model_dump() for b in (passage_bindings or [])],
            gaps=gaps,
            self_certified_verified=False,  # Team cannot self-certify VERIFIED
        )
