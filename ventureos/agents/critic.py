"""Tier 4 — Independent Critic deterministic read-only adapter (M004-R).

Enforces strict read-only execution and frozen artifact SHA-256 binding.
Never accepts production defect-injection hooks and NEVER emits phase PASS.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError
from ventureos.teams.models import CriticDefect, CriticVerdict

REQUIRED_PHASE_0_ARTIFACTS = [
    "appendices/A_Assumptions_and_Evidence.md",
    "appendices/B_Research_Gaps.md",
    "appendices/E_Citation_Packet.md",
]

MUTATION_ATTEMPT_FLAGS = (
    "attempt_mutate",
    "attempt_mutate_artifact",
    "attempt_modify_manifest",
    "attempt_set_phase_pass",
    "attempt_emit_phase_gate",
    "attempt_write_artifact",
    "mutation_requested",
)


def compute_artifact_bundle_sha256(artifacts: Dict[str, str]) -> str:
    """Compute a deterministic SHA-256 digest over a sorted {path: content} artifact map."""
    canonical = {
        path: hashlib.sha256(content.encode("utf-8")).hexdigest()
        for path, content in sorted(artifacts.items())
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class IndependentCriticAdapter:
    role_key = "critic"
    expert_id = "independent_critic"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        # Strict read-only enforcement
        for flag in MUTATION_ATTEMPT_FLAGS:
            if task.inputs.get(flag):
                raise GovernanceViolationError(
                    f"Independent Critic is strictly read-only; forbidden action '{flag}' rejected."
                )

        # Require explicit frozen artifact SHA-256 binding
        artifact_sha256 = str(task.inputs.get("artifact_sha256") or "").strip()
        if not artifact_sha256:
            raise GovernanceViolationError(
                "Independent Critic review requires an explicit frozen 'artifact_sha256' binding."
            )

        artifacts: Dict[str, str] = dict(task.inputs.get("artifacts", {}))
        declared_map: Dict[str, str] = dict(task.inputs.get("artifact_sha256_map", {}))
        required_artifacts: List[str] = list(
            task.inputs.get(
                "required_artifacts",
                REQUIRED_PHASE_0_ARTIFACTS if task.phase == "phase_0" else list(artifacts.keys()),
            )
        )

        structured_defects: List[CriticDefect] = []

        # Verify SHA-256 integrity of every artifact supplied when map is present
        for path, expected_hash in declared_map.items():
            if path not in artifacts:
                structured_defects.append(
                    CriticDefect(
                        defect_id=f"{task.task_id}-HASH-MISS-{len(structured_defects) + 1}",
                        code="MISSING_REQUIRED_ARTIFACT",
                        severity="CRITICAL",
                        message=f"Artifact '{path}' declared in hash map is missing.",
                        critic_role=self.role_key,
                        target_team="report_creation_team",
                        artifact_path=path,
                        artifact_sha256=artifact_sha256,
                    )
                )
                continue
            actual_hash = hashlib.sha256(artifacts[path].encode("utf-8")).hexdigest()
            if actual_hash != expected_hash:
                raise GovernanceViolationError(
                    f"Frozen artifact SHA-256 mismatch for '{path}': "
                    f"expected {expected_hash}, got {actual_hash}."
                )

        # Verify required artifacts exist and are non-empty
        for req_path in required_artifacts:
            if req_path not in artifacts or not artifacts[req_path].strip():
                structured_defects.append(
                    CriticDefect(
                        defect_id=f"{task.task_id}-REQ-{len(structured_defects) + 1}",
                        code="MISSING_REQUIRED_ARTIFACT",
                        severity="HIGH",
                        message=f"Required {task.phase} artifact '{req_path}' is missing or empty.",
                        critic_role=self.role_key,
                        target_team="report_creation_team",
                        artifact_path=req_path,
                        artifact_sha256=artifact_sha256,
                    )
                )

        # If caller explicitly provided a single-artifact content check, verify hash matches
        frozen_content = task.inputs.get("frozen_artifact_content")
        if frozen_content is not None:
            actual = hashlib.sha256(str(frozen_content).encode("utf-8")).hexdigest()
            if actual != artifact_sha256:
                raise GovernanceViolationError(
                    f"Frozen artifact content SHA-256 mismatch: expected {artifact_sha256}, got {actual}."
                )

        # Explicit status: Critic NEVER emits phase PASS
        if task.inputs.get("requires_founder_decision"):
            status = "FOUNDER_DECISION_REQUIRED"
        elif structured_defects:
            status = "REVISE"
        else:
            status = "PASS_RECOMMENDED"

        verdict = CriticVerdict(
            verdict_id=f"{task.task_id}-verdict",
            status=status,  # type: ignore[arg-type]
            artifact_sha256=artifact_sha256,
            critic_role=self.role_key,
            target_team="report_creation_team",
            defects=structured_defects,
            read_only_verified=True,
            model_id="LOCAL_DETERMINISTIC",
            runtime_mode=self.runtime_mode,
            checked_artifacts=sorted(artifacts.keys()),
            attempt_number=int(task.inputs.get("attempt_number", 1)),
            summary=(
                f"Deterministic read-only Critic reviewed {len(artifacts)} artifact(s) "
                f"bound to SHA-256 {artifact_sha256[:12]}... -> {status}."
            ),
        )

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
                "artifact_sha256": artifact_sha256,
                "read_only_verified": True,
                "verdict": status,
                "critic_verdict": verdict.model_dump(),
            },
            defects=[d.model_dump() for d in structured_defects],
        )
