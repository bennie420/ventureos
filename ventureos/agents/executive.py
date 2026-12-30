"""Tier 1 — Executive Director deterministic adapter (orchestrates only)."""

from __future__ import annotations

from typing import List

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError


class ExecutiveAdapter:
    role_key = "executive"
    expert_id = "executive_director"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        if task.inputs.get("attempt_set_phase_pass"):
            raise GovernanceViolationError(
                "Executive cannot directly mark a phase PASS; only WorkflowEngine may."
            )
        if task.inputs.get("attempt_draft_prose"):
            raise GovernanceViolationError("Executive cannot draft packet prose.")

        questions: List[str] = list(
            task.inputs.get(
                "research_questions",
                [
                    "What is founder-provided versus independently supported?",
                    "Which market, technical, or regulatory inputs remain UNKNOWN?",
                ],
            )
        )
        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "research_question_planning",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={
                "delegated_tasks": [
                    {
                        "role_key": "researcher",
                        "deliverable": "phase_0_research_findings",
                        "questions": questions,
                        "evidence_requirements": [
                            "source_reference_or_assumption_id",
                            "evidence_grade",
                            "as_of_date",
                        ],
                    },
                    {
                        "role_key": "opposing_view",
                        "deliverable": "phase_0_opposing_challenges",
                        "questions": ["What could invalidate the primary venture thesis?"],
                    },
                    {
                        "role_key": "fact_checker",
                        "deliverable": "phase_0_citation_check",
                        "questions": ["Do all sourced claims resolve to valid citation IDs?"],
                    },
                ],
                "founder_gate_required": bool(task.inputs.get("requires_founder_decision")),
            },
        )
