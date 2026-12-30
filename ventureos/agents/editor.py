"""Tier 3b — Editor deterministic adapter with strict structured fact mutation lock."""

from __future__ import annotations

from typing import Dict, List

from ventureos.agents.base import AgentResult, AgentTask
from ventureos.qa.fact_integrity import ProtectedFact, validate_fact_integrity


class EditorAdapter:
    role_key = "editor"
    expert_id = "editor"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        artifacts: Dict[str, str] = dict(task.inputs.get("artifacts", {}))
        locked_tokens: List[str] = list(task.inputs.get("locked_tokens", []))

        defects = []
        for path, text in artifacts.items():
            for token in locked_tokens:
                if token and token not in text:
                    defects.append(
                        {
                            "code": "MUTATION_LOCK_VIOLATION",
                            "artifact": path,
                            "message": f"Locked token '{token}' missing or altered in {path}.",
                        }
                    )

        # Structured fact integrity validation (M003 v1.1)
        baseline_raw = task.inputs.get("baseline_facts")
        candidate_raw = task.inputs.get("candidate_facts")
        if baseline_raw is not None and candidate_raw is not None:
            baseline = [ProtectedFact.model_validate(f) for f in baseline_raw]
            candidate = [ProtectedFact.model_validate(f) for f in candidate_raw]
            fi_result = validate_fact_integrity(baseline, candidate)
            if not fi_result.ok:
                defects.extend(fi_result.defects)

        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "fact_mutation_check",
            runtime_mode=self.runtime_mode,
            status="COMPLETED" if not defects else "REVISE",
            outputs={"artifacts": artifacts, "mutation_lock_ok": len(defects) == 0},
            defects=defects,
        )
