"""Tier 3a — Document Planner and Writer deterministic adapters."""

from __future__ import annotations

from typing import Any, Dict, List

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError


class DocumentPlannerAdapter:
    role_key = "document_planner"
    expert_id = "document_planner"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "document_planning",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={
                "planned_artifacts": [
                    "appendices/A_Assumptions_and_Evidence.md",
                    "appendices/B_Research_Gaps.md",
                    "appendices/E_Citation_Packet.md",
                ]
            },
        )


class WriterAdapter:
    role_key = "writer"
    expert_id = "writer"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        # T-11: Writer cannot self-approve outputs.
        if task.inputs.get("attempt_self_approve"):
            raise GovernanceViolationError(
                "Writer cannot mark own output APPROVED; independent Critic QA is required."
            )

        claims: List[Dict[str, Any]] = list(task.inputs.get("classified_claims", []))
        gaps: List[Dict[str, Any]] = list(task.inputs.get("gaps", []))
        citations: List[Dict[str, Any]] = list(task.inputs.get("citations", []))
        challenges: List[Dict[str, Any]] = list(task.inputs.get("opposing_challenges", []))

        lines_a = ["# Appendix A: Assumptions and Evidence", ""]
        for c in claims:
            cits = ", ".join(c.get("citation_ids", [])) or "NONE"
            lines_a.append(
                f"- `{c['claim_id']}` [{c.get('evidence_class', 'UNKNOWN')}] "
                f"(Citations: {cits}): {c.get('text', '')}"
            )

        lines_b = ["# Appendix B: Research Gaps & Challenges", ""]
        for g in gaps:
            lines_b.append(f"- `{g['claim_id']}` [{g.get('evidence_class', 'UNKNOWN')}]: {g.get('text', '')}")
        for ch in challenges:
            lines_b.append(f"- [OPPOSING_VIEW] `{ch['claim_id']}`: {ch['challenge']}")

        lines_e = ["# Appendix E: Citation Packet", ""]
        for cit in citations:
            lines_e.append(
                f"- `{cit['citation_id']}` -> `{cit['claim_id']}` "
                f"({cit['verification_status']}): {cit['url_or_ref']}"
            )

        artifacts = {
            "appendices/A_Assumptions_and_Evidence.md": "\n".join(lines_a) + "\n",
            "appendices/B_Research_Gaps.md": "\n".join(lines_b) + "\n",
            "appendices/E_Citation_Packet.md": "\n".join(lines_e) + "\n",
        }
        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "phase_0_drafting",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={"artifacts": artifacts, "approval_status": "DRAFT_PENDING_QA"},
        )
