"""Tier 4 — Independent Critic deterministic read-only adapter.

NOTE: In M002, this remains deterministic criticism, NOT an independent AI review.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ventureos.agents.base import AgentResult, AgentTask

REQUIRED_PHASE_0_ARTIFACTS = [
    "appendices/A_Assumptions_and_Evidence.md",
    "appendices/B_Research_Gaps.md",
    "appendices/E_Citation_Packet.md",
]


class IndependentCriticAdapter:
    role_key = "critic"
    expert_id = "independent_critic"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        artifacts: Dict[str, str] = dict(task.inputs.get("artifacts", {}))
        defects: List[Dict[str, Any]] = list(task.inputs.get("inject_defects", []))

        for req_path in REQUIRED_PHASE_0_ARTIFACTS:
            if req_path not in artifacts or not artifacts[req_path].strip():
                defects.append(
                    {
                        "code": "MISSING_REQUIRED_ARTIFACT",
                        "artifact": req_path,
                        "message": f"Required Phase 0 artifact '{req_path}' is missing or empty.",
                    }
                )

        if task.inputs.get("requires_founder_decision"):
            status = "FOUNDER_DECISION_REQUIRED"
        elif defects:
            status = "REVISE"
        else:
            status = "PASS"

        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "artifact_quality_review",
            runtime_mode=self.runtime_mode,
            status=status,
            outputs={
                "critic_mode": "DETERMINISTIC_READ_ONLY_NOT_AI_REVIEW",
                "checked_artifacts": sorted(artifacts.keys()),
                "verdict": status,
            },
            defects=defects,
        )
