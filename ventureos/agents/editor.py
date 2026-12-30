"""Tier 3b — Editor deterministic adapter with strict structured fact mutation lock."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ventureos.agents.base import AgentResult, AgentTask
from ventureos.qa.fact_integrity import ProtectedFact, validate_fact_integrity


def enforce_mutation_lock(
    artifacts: Dict[str, str],
    *,
    locked_tokens: Optional[List[str]] = None,
    baseline_facts: Optional[List[ProtectedFact]] = None,
    candidate_facts: Optional[List[ProtectedFact]] = None,
    locked_dates: Optional[List[str]] = None,
    locked_citations: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """Verify no unauthorized mutation to locked tokens, numbers, dates, citations, formulas, or statuses."""
    defects: List[Dict[str, str]] = []
    tokens = list(locked_tokens or []) + list(locked_dates or []) + list(locked_citations or [])

    for path, text in artifacts.items():
        for token in tokens:
            if token and token not in text:
                defects.append(
                    {
                        "code": "MUTATION_LOCK_VIOLATION",
                        "artifact": path,
                        "message": f"Locked token '{token}' missing or altered in {path}.",
                    }
                )

    if baseline_facts is not None and candidate_facts is not None:
        fi_result = validate_fact_integrity(baseline_facts, candidate_facts)
        if not fi_result.ok:
            defects.extend(fi_result.defects)

    return defects


class EditorAdapter:
    role_key = "editor"
    expert_id = "editor"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        artifacts: Dict[str, str] = dict(task.inputs.get("artifacts", {}))
        locked_tokens: List[str] = list(task.inputs.get("locked_tokens", []))
        locked_dates: List[str] = list(task.inputs.get("locked_dates", []))
        locked_citations: List[str] = list(task.inputs.get("locked_citations", []))

        baseline_raw = task.inputs.get("baseline_facts")
        candidate_raw = task.inputs.get("candidate_facts")
        baseline = (
            [ProtectedFact.model_validate(f) for f in baseline_raw]
            if baseline_raw is not None
            else None
        )
        candidate = (
            [ProtectedFact.model_validate(f) for f in candidate_raw]
            if candidate_raw is not None
            else None
        )

        # Reject partial lock specification: baseline without candidate cannot pass silently.
        defects: List[Dict[str, Any]] = []
        if baseline is not None and candidate is None:
            defects.append(
                {
                    "code": "MUTATION_LOCK_VIOLATION",
                    "field": "candidate_facts",
                    "message": "Baseline locked facts provided without candidate_facts for verification.",
                }
            )
        else:
            defects.extend(
                enforce_mutation_lock(
                    artifacts,
                    locked_tokens=locked_tokens,
                    baseline_facts=baseline,
                    candidate_facts=candidate,
                    locked_dates=locked_dates,
                    locked_citations=locked_citations,
                )
            )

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
