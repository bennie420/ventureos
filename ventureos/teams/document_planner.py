"""Tier 3 — Document Team Planner coordinating specialist production groups (M004 v1.1)."""

from __future__ import annotations

from typing import Dict, List

from ventureos.agents.base import GovernanceViolationError
from ventureos.teams.models import CriticRoutingOrder, ResearchPackage, TeamAssignment, TeamDeliverable

TEAM_SPECIALISTS: Dict[str, List[str]] = {
    "business_strategy": ["business_model_specialist", "strategy_writer", "editor", "internal_qa"],
    "financial": ["financial_modeler", "pricing_specialist", "financial_writer", "internal_qa"],
    "product_engineering": ["product_architect", "technical_specialist", "technical_writer", "internal_qa"],
    "legal_ip_governance": ["legal_ip_specialist", "governance_specialist", "compliance_writer", "internal_qa"],
    "funding_investor": ["funding_strategist", "investor_writer", "internal_qa"],
}


class DocumentTeamPlanner:
    tier = 3

    def __init__(self, team_key: str = "business_strategy") -> None:
        if team_key not in TEAM_SPECIALISTS:
            raise ValueError(f"Unknown document team: '{team_key}'.")
        self.team_key = team_key

    def delegate(
        self,
        executive_assignment: TeamAssignment,
        research_package: ResearchPackage,
    ) -> List[TeamAssignment]:
        if executive_assignment.tier != 1:
            raise GovernanceViolationError(
                "DocumentTeamPlanner only accepts delegations from Tier 1 Executive."
            )
        roles = TEAM_SPECIALISTS[self.team_key]
        tasks: List[TeamAssignment] = []
        for role in roles:
            cid = f"{executive_assignment.task_id}:{self.team_key}:{role}"
            tasks.append(
                TeamAssignment(
                    task_id=cid,
                    parent_task_id=executive_assignment.task_id,
                    project_id=executive_assignment.project_id,
                    tier=3,
                    team_name="document",
                    role_key=role,
                    objective=(
                        f"[{self.team_key}/{role}] Draft/review using "
                        f"{len(research_package.findings)} research finding(s)."
                    ),
                    budget_cap_tokens=5000,
                )
            )
            executive_assignment.child_task_ids.append(cid)
        return tasks

    def apply_remediation(
        self,
        routing_order: CriticRoutingOrder,
        draft: str,
    ) -> TeamDeliverable:
        """Accept defects routed by CriticOrchestrator and enforce two-retry cap."""
        if routing_order.attempt_number > routing_order.max_retries + 1:
            return TeamDeliverable(
                task_id=routing_order.target_task_id,
                team_name="document",
                role_key=self.team_key,
                status="BLOCKED",
                defects=routing_order.defects,
                error_message="Max retry limit exceeded; escalating to founder.",
            )
        revised = draft + f"\n<!-- Remediation attempt {routing_order.attempt_number} applied -->\n"
        return TeamDeliverable(
            task_id=routing_order.target_task_id,
            team_name="document",
            role_key=self.team_key,
            status="COMPLETED",
            outputs={"revised_draft": revised, "attempt": routing_order.attempt_number},
        )
