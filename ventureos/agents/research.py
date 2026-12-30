"""Tier 2 — Researcher, Opposing View, and Fact Checker deterministic adapters."""

from __future__ import annotations

from typing import Any, Dict, List

from ventureos.agents.base import AgentResult, AgentTask


class ResearcherAdapter:
    role_key = "researcher"
    expert_id = "researcher"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        raw_claims: List[Dict[str, Any]] = list(task.inputs.get("claims", []))
        classified: List[Dict[str, Any]] = []
        citations: List[Dict[str, Any]] = []

        for idx, c in enumerate(raw_claims, start=1):
            claim_id = c.get("claim_id", f"CLM-{idx:03d}")
            source_ref = c.get("source_ref")
            if source_ref:
                cit_id = f"CIT-{idx:03d}"
                evidence_class = c.get("evidence_class", "SUPPORTED")
                citations.append(
                    {
                        "citation_id": cit_id,
                        "claim_id": claim_id,
                        "source_type": c.get("source_type", "user_artifact"),
                        "url_or_ref": source_ref,
                        "verification_status": evidence_class,
                        "exact_note": c.get("text", ""),
                    }
                )
                classified.append(
                    {
                        "claim_id": claim_id,
                        "text": c.get("text", ""),
                        "evidence_class": evidence_class,
                        "citation_ids": [cit_id],
                    }
                )
            else:
                # T-10: Unsupported claims MUST remain UNKNOWN or ASSUMED; never fabricate citations.
                classified.append(
                    {
                        "claim_id": claim_id,
                        "text": c.get("text", ""),
                        "evidence_class": "UNKNOWN" if c.get("requires_source", True) else "ASSUMED",
                        "citation_ids": [],
                    }
                )

        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "evidence_classification",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={
                "classified_claims": classified,
                "citations": citations,
                "gaps": [c for c in classified if c["evidence_class"] in ("UNKNOWN", "ASSUMED")],
            },
        )


class OpposingViewAdapter:
    role_key = "opposing_view"
    expert_id = "opposing_view"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        claims: List[Dict[str, Any]] = list(task.inputs.get("classified_claims", []))
        challenges = [
            {
                "claim_id": c["claim_id"],
                "challenge": (
                    f"Verify independently before relying on '{c.get('text', '')}' "
                    f"(current grade: {c.get('evidence_class', 'UNKNOWN')})."
                ),
                "source_role": self.role_key,
                "independent_record": True,
            }
            for c in claims
        ]
        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "opposing_view_analysis",
            runtime_mode=self.runtime_mode,
            status="COMPLETED",
            outputs={"opposing_challenges": challenges},
        )


class FactCheckerAdapter:
    role_key = "fact_checker"
    expert_id = "fact_checker"
    runtime_mode = "LOCAL_DETERMINISTIC"

    def execute(self, task: AgentTask) -> AgentResult:
        claims: List[Dict[str, Any]] = list(task.inputs.get("classified_claims", []))
        citations: List[Dict[str, Any]] = list(task.inputs.get("citations", []))
        cit_ids = {c["citation_id"] for c in citations}

        defects: List[Dict[str, Any]] = []
        for c in claims:
            if c.get("evidence_class") in ("VERIFIED", "SUPPORTED"):
                bound = c.get("citation_ids", [])
                if not bound or not all(cid in cit_ids for cid in bound):
                    defects.append(
                        {
                            "code": "UNBOUND_CITATION",
                            "claim_id": c["claim_id"],
                            "message": f"Claim {c['claim_id']} lacks a valid bound citation_id.",
                        }
                    )

        return AgentResult(
            task_id=task.task_id,
            expert_id=self.expert_id,
            role_key=self.role_key,
            skill_id=task.skill_id or "citation_validation",
            runtime_mode=self.runtime_mode,
            status="COMPLETED" if not defects else "REVISE",
            outputs={"checked_claim_count": len(claims), "valid": len(defects) == 0},
            defects=defects,
        )
