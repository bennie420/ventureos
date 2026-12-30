"""Tier 2 — Researcher, Opposing View, and Fact Checker deterministic adapters."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from ventureos.agents.base import AgentResult, AgentTask
from ventureos.teams.provenance import CuratedSource, PassageBinding, verify_all_bindings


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
            conflicts_with = list(c.get("conflicts_with") or [])
            requested_class = str(c.get("evidence_class", "SUPPORTED")).strip().upper()

            if conflicts_with or requested_class == "CONFLICTED":
                classified.append(
                    {
                        "claim_id": claim_id,
                        "text": c.get("text", ""),
                        "evidence_class": "CONFLICTED",
                        "citation_ids": [],
                        "conflicts_with": conflicts_with,
                    }
                )
            elif source_ref:
                cit_id = f"CIT-{idx:03d}"
                # Never silently self-promote unsupported/founder inputs to VERIFIED.
                if requested_class == "VERIFIED" and not c.get("independently_verified", False):
                    evidence_class = "SUPPORTED"
                elif requested_class in ("FOUNDER_INPUT", "SUPPORTED", "INFERRED", "ASSUMED", "UNKNOWN", "VERIFIED"):
                    evidence_class = requested_class
                else:
                    evidence_class = "SUPPORTED"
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
                "gaps": [
                    c for c in classified if c["evidence_class"] in ("UNKNOWN", "ASSUMED", "CONFLICTED")
                ],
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
        cit_ids = {c["citation_id"] for c in citations if c.get("citation_id")}
        raw_known: Optional[List[str]] = task.inputs.get("known_citation_ids")
        known_cit_ids: Optional[Set[str]] = set(raw_known) if raw_known is not None else None

        defects: List[Dict[str, Any]] = []
        for c in claims:
            ev_class = c.get("evidence_class")
            bound = c.get("citation_ids", [])
            if ev_class == "CONFLICTED":
                defects.append(
                    {
                        "code": "CONFLICTED_CLAIM",
                        "claim_id": c["claim_id"],
                        "message": f"Claim {c['claim_id']} is CONFLICTED and requires resolution.",
                    }
                )
            elif ev_class in ("VERIFIED", "SUPPORTED"):
                if not bound or not all(cid in cit_ids for cid in bound):
                    defects.append(
                        {
                            "code": "UNBOUND_CITATION",
                            "claim_id": c["claim_id"],
                            "message": f"Claim {c['claim_id']} lacks a valid bound citation_id.",
                        }
                    )
            if known_cit_ids is not None:
                for cid in bound:
                    if cid not in known_cit_ids:
                        defects.append(
                            {
                                "code": "FABRICATED_CITATION",
                                "claim_id": c["claim_id"],
                                "message": f"Claim {c['claim_id']} cites unknown citation_id '{cid}'.",
                            }
                        )

        raw_bindings = task.inputs.get("passage_bindings")
        raw_sources = task.inputs.get("sources_by_id")
        if raw_bindings is not None and raw_sources is not None:
            parsed_bindings = [
                b if isinstance(b, PassageBinding) else PassageBinding(**b) for b in raw_bindings
            ]
            parsed_sources = {
                k: (v if isinstance(v, CuratedSource) else CuratedSource(**v))
                for k, v in raw_sources.items()
            }
            for failed_claim in verify_all_bindings(parsed_bindings, parsed_sources):
                defects.append(
                    {
                        "code": "INVALID_PASSAGE_BINDING",
                        "claim_id": failed_claim,
                        "message": f"Claim {failed_claim} failed verbatim passage binding verification.",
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
