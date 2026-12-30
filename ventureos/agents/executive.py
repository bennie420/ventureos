"""Tier 1 — Executive Director adapter (delegates ONLY to team planners)."""

from __future__ import annotations

from typing import List, Optional

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError
from ventureos.teams.models import ALLOWED_EXECUTIVE_PLANNERS, ExecutivePlan

ALLOWED_TEAM_PLANNERS = ALLOWED_EXECUTIVE_PLANNERS


def build_executive_plan(
    project_id: str,
    phase: str,
    objective: str,
    requested_delegates: Optional[List[str]] = None,
    risk_flags: Optional[List[str]] = None,
    requires_founder_decision: bool = False,
) -> ExecutivePlan:
    """Construct a validated Tier 1 ExecutivePlan delegating strictly to team planners."""
    delegates = list(requested_delegates) if requested_delegates is not None else list(ALLOWED_TEAM_PLANNERS)
    illegal = [d for d in delegates if d not in ALLOWED_TEAM_PLANNERS]
    if illegal:
        raise GovernanceViolationError(
            f"Executive Director may delegate ONLY to team planners {ALLOWED_TEAM_PLANNERS}; "
            f"direct delegation to leaf specialist(s) rejected: {illegal}"
        )
    return ExecutivePlan(
        project_id=project_id,
        phase=phase,
        objective=objective,
        delegated_planners=delegates,  # type: ignore[arg-type]
        team_objectives={
            "research_planner": f"Coordinate Wave 1 evidence gathering and verification for {phase}.",
            "report_planner": f"Coordinate Wave 1 structure prep and Wave 2 grounded drafting for {phase}.",
            "judge_orchestrator": f"Coordinate independent read-only Critic evaluation of frozen {phase} artifacts.",
        },
        risk_flags=list(risk_flags or []),
        requires_founder_decision=requires_founder_decision,
    )


class ExecutiveAdapter:
    role_key = "executive"
    expert_id = "executive_director"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        if (
            task.inputs.get("attempt_set_phase_pass")
            or task.inputs.get("attempt_emit_phase_gate")
            or task.inputs.get("attempt_emit_phase_gate_decided")
        ):
            raise GovernanceViolationError(
                "Executive cannot emit PHASE_GATE_DECIDED or mark a phase PASS; "
                "only WorkflowEngine.evaluate_phase_gate() may."
            )
        if task.inputs.get("attempt_draft_prose"):
            raise GovernanceViolationError("Executive cannot draft packet prose.")
        if task.inputs.get("attempt_delegate_leaf_specialist"):
            raise GovernanceViolationError(
                "Executive cannot delegate directly to individual leaf specialists; "
                f"delegate only to team planners {ALLOWED_TEAM_PLANNERS}."
            )

        requested_delegates = task.inputs.get("requested_delegates")
        if requested_delegates is not None:
            illegal = [d for d in requested_delegates if d not in ALLOWED_TEAM_PLANNERS]
            if illegal:
                raise GovernanceViolationError(
                    f"Executive cannot delegate directly to leaf specialist(s) {illegal}; "
                    f"allowed team planners: {ALLOWED_TEAM_PLANNERS}."
                )

        questions: List[str] = list(
            task.inputs.get(
                "research_questions",
                [
                    "What is founder-provided versus independently supported?",
                    "Which market, technical, or regulatory inputs remain UNKNOWN?",
                ],
            )
        )
        objective = str(
            task.inputs.get(
                "objective",
                f"Coordinate hierarchical execution for {task.phase} of {task.project_id}.",
            )
        )
        plan = build_executive_plan(
            project_id=task.project_id,
            phase=task.phase,
            objective=objective,
            requested_delegates=requested_delegates,
            risk_flags=task.inputs.get("risk_flags"),
            requires_founder_decision=bool(task.inputs.get("requires_founder_decision")),
        )

        planner_specs = {
            "research_planner": {
                "role_key": "research_planner",
                "team_name": "research_team",
                "deliverable": f"{task.phase}_research_package",
                "questions": questions,
                "evidence_requirements": [
                    "source_reference_or_assumption_id",
                    "evidence_grade",
                    "as_of_date",
                ],
            },
            "report_planner": {
                "role_key": "report_planner",
                "team_name": "report_creation_team",
                "deliverable": f"{task.phase}_report_package",
                "questions": [
                    "Which canonical sections and placeholders are required prior to evidence join?",
                    "Which verified Blackboard citations ground each drafted section?",
                ],
            },
            "judge_orchestrator": {
                "role_key": "judge_orchestrator",
                "team_name": "judge_team",
                "deliverable": f"{task.phase}_independent_critic_verdict",
                "questions": [
                    "Do all claims bind accurately to curated sources and frozen artifact SHA-256?",
                    "Are any defects blocking recommendation to WorkflowEngine?",
                ],
            },
        }
        delegated_tasks = [planner_specs[p] for p in plan.delegated_planners]

        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "research_question_planning",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={
                "delegated_tasks": delegated_tasks,
                "executive_plan": plan.model_dump(),
                "founder_gate_required": plan.requires_founder_decision,
            },
        )
