"""Tier 3a — Document Planner and Writer deterministic adapters (M002/M004-R)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError


def bind_grounded_evidence(
    claims: List[Dict[str, Any]],
    citations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Bind Writer claim statements strictly to verified/known Blackboard citations.

    Never fabricates citations: claims citing an unknown citation_id are rejected
    into `unverified_claims`, and unsourced claims remain labeled UNKNOWN/ASSUMED.
    """
    citations_by_id: Dict[str, Dict[str, Any]] = {
        str(c["citation_id"]): c for c in citations if c.get("citation_id")
    }
    grounded_lines: List[str] = []
    unverified_claims: List[Dict[str, Any]] = []
    used_citation_ids: List[str] = []

    for claim in claims:
        claim_id = str(claim.get("claim_id", "CLM-UNKNOWN"))
        raw_grade = str(claim.get("evidence_class") or claim.get("classification") or "UNKNOWN")
        text = str(claim.get("text", "")).strip()
        claim_cits = [str(cid) for cid in claim.get("citation_ids", []) if cid]
        if claim.get("citation_id") and str(claim["citation_id"]) not in claim_cits:
            claim_cits.append(str(claim["citation_id"]))

        missing_cits = [cid for cid in claim_cits if cid not in citations_by_id]
        if missing_cits:
            unverified_claims.append(
                {
                    "claim_id": claim_id,
                    "reason": f"UNKNOWN_CITATION_REFERENCE: {', '.join(missing_cits)}",
                    "evidence_class": "UNKNOWN",
                    "text": text,
                }
            )
            grounded_lines.append(
                f"- `{claim_id}` [UNKNOWN] (Citations: NONE; rejected unknown ref "
                f"{', '.join(missing_cits)}): {text}"
            )
            continue

        if not claim_cits and raw_grade == "VERIFIED":
            unverified_claims.append(
                {
                    "claim_id": claim_id,
                    "reason": "VERIFIED_CLAIM_MISSING_CITATION",
                    "evidence_class": "UNKNOWN",
                    "text": text,
                }
            )
            grounded_lines.append(f"- `{claim_id}` [UNKNOWN] (Citations: NONE): {text}")
            continue

        cit_label = ", ".join(claim_cits) if claim_cits else "NONE"
        used_citation_ids.extend(claim_cits)
        grounded_lines.append(f"- `{claim_id}` [{raw_grade}] (Citations: {cit_label}): {text}")

    return {
        "grounded_lines": grounded_lines,
        "used_citation_ids": sorted(set(used_citation_ids)),
        "unverified_claims": unverified_claims,
    }


def render_grounded_draft(
    doc_id: str,
    structure_prep: Dict[str, Any],
    claims: List[Dict[str, Any]],
    citations: List[Dict[str, Any]],
    challenges: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Combine a Wave 1 structure skeleton with Blackboard-verified Wave 2 evidence."""
    bound = bind_grounded_evidence(claims, citations)
    title = str(structure_prep.get("title") or doc_id)
    evidence_block = (
        "\n".join(bound["grounded_lines"])
        if bound["grounded_lines"]
        else "- No claims supplied (`UNKNOWN`)."
    )

    lines = [
        f"# {title}",
        "",
        f"- **Document ID:** `{doc_id}`",
        "- **Status:** `DRAFT_PENDING_QA`",
        f"- **Citations Used:** {', '.join(bound['used_citation_ids']) if bound['used_citation_ids'] else 'NONE'}",
        "",
        "## Evidence & Claims Basis",
        evidence_block,
        "",
    ]
    if challenges:
        lines.append("## Opposing Views & Risks")
        for ch in challenges:
            lines.append(
                f"- [OPPOSING_VIEW] `{ch.get('claim_id', 'CLM-UNKNOWN')}`: "
                f"{ch.get('challenge', '')}"
            )
        lines.append("")
    if bound["unverified_claims"]:
        lines.append("## Unverified Claims & Gaps")
        for gap in bound["unverified_claims"]:
            lines.append(f"- `{gap['claim_id']}` [{gap['reason']}]: {gap['text']}")
        lines.append("")
    return "\n".join(lines)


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
            skill_id=task.skill_id or "structured_markdown_authoring",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={"artifacts": artifacts, "approval_status": "DRAFT_PENDING_QA"},
        )
