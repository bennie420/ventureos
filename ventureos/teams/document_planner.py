"""Tier 3 — Document / Report Creation Team Planner (M004/M004-R)."""

from __future__ import annotations

import hashlib
from typing import Any, Callable, Dict, Iterable, List, Optional

from ventureos.agents.base import GovernanceViolationError
from ventureos.experts.registry import REPORT_SPECIALIST_IDS, select_report_specialists
from ventureos.teams.models import CriticRoutingOrder, ResearchPackage, TeamAssignment, TeamDeliverable

TEAM_SPECIALISTS: Dict[str, List[str]] = {
    "business_strategy": ["business_model_specialist", "strategy_writer", "editor", "internal_qa"],
    "financial": ["financial_modeler", "pricing_specialist", "financial_writer", "internal_qa"],
    "product_engineering": ["product_architect", "technical_specialist", "technical_writer", "internal_qa"],
    "legal_ip_governance": ["legal_ip_specialist", "governance_specialist", "compliance_writer", "internal_qa"],
    "funding_investor": ["funding_strategist", "investor_writer", "internal_qa"],
}

# Canonical 8-specialist Report Creation Team roster aligned with ExpertRegistry.
REPORT_TEAM_SPECIALISTS: List[str] = list(REPORT_SPECIALIST_IDS)

DEFAULT_CANONICAL_SECTIONS: List[str] = [
    "Executive Summary",
    "Evidence & Claims Basis",
    "Analysis & Recommendations",
    "Assumptions, Risks & Open Items",
]


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class DocumentTeamPlanner:
    tier = 3

    def __init__(self, team_key: str = "business_strategy") -> None:
        if team_key not in TEAM_SPECIALISTS:
            raise ValueError(f"Unknown document team: '{team_key}'.")
        self.team_key = team_key
        self._version_history: Dict[str, List[Dict[str, Any]]] = {}

    def select_specialists(
        self,
        domains: Optional[Iterable[str]] = None,
        risk_flags: Optional[Iterable[str]] = None,
        phase: Optional[str] = None,
    ) -> List[str]:
        """Dynamically select Report Creation Team specialist IDs."""
        return [
            s.expert_id
            for s in select_report_specialists(domains=domains, risk_flags=risk_flags, phase=phase)
        ]

    def prepare_structure(
        self,
        doc_id: str,
        canonical_requirements: Dict[str, Any] | List[str] | None = None,
        available_source_ids: Optional[List[str]] = None,
        title: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Wave 1 structure prep: headings, missing inputs, and [PENDING_EVIDENCE] slots.

        Strictly emits ZERO factual or numeric claims prior to Wave 1 JoinNode barrier.
        """
        source_ids = sorted(set(available_source_ids or []))
        required_inputs: List[str] = []
        raw_sections: List[str] = []

        if isinstance(canonical_requirements, dict):
            raw_sections = [
                str(s).strip()
                for s in canonical_requirements.get("sections", [])
                if str(s).strip()
            ]
            required_inputs = [
                str(r).strip()
                for r in canonical_requirements.get("required_inputs", [])
                if str(r).strip()
            ]
            if not title and canonical_requirements.get("title"):
                title = str(canonical_requirements["title"])
        elif isinstance(canonical_requirements, list):
            raw_sections = [str(s).strip() for s in canonical_requirements if str(s).strip()]

        section_names = raw_sections or list(DEFAULT_CANONICAL_SECTIONS)
        doc_title = title or doc_id.replace("_", " ")

        missing_inputs: List[str] = []
        if not source_ids:
            missing_inputs.append("verified_source_ids")
        for req in required_inputs:
            if req not in source_ids and req not in missing_inputs:
                missing_inputs.append(req)

        sections: List[Dict[str, Any]] = [
            {
                "heading": name,
                "status": "PENDING_EVIDENCE",
                "placeholder": f"[PENDING_EVIDENCE: {doc_id} / {name}]",
            }
            for name in section_names
        ]

        skeleton_lines = [
            f"# {doc_title}",
            "",
            f"- **Document ID:** `{doc_id}`",
            f"- **Team:** `{self.team_key}`",
            "- **Wave:** `1` (Structure Prep — pre-join)",
            "- **Evidence Status:** `PENDING_EVIDENCE`",
            f"- **Available Sources:** {', '.join(source_ids) if source_ids else 'NONE'}",
            "",
        ]
        for sec in sections:
            skeleton_lines.extend(
                [
                    f"## {sec['heading']}",
                    sec["placeholder"],
                    "",
                ]
            )
        if missing_inputs:
            skeleton_lines.append("## Missing Inputs")
            for item in missing_inputs:
                skeleton_lines.append(f"- `[PENDING_EVIDENCE]` Missing input: `{item}`")
            skeleton_lines.append("")

        skeleton_md = "\n".join(skeleton_lines)
        return {
            "doc_id": doc_id,
            "team_key": self.team_key,
            "title": doc_title,
            "wave": 1,
            "status": "STRUCTURE_READY",
            "contains_factual_claims": False,
            "sections": sections,
            "missing_inputs": missing_inputs,
            "available_source_ids": source_ids,
            "markdown_skeleton": skeleton_md,
            "skeleton_sha256": _sha256_text(skeleton_md),
        }

    def delegate(
        self,
        executive_assignment: TeamAssignment,
        research_package: ResearchPackage,
    ) -> List[TeamAssignment]:
        if executive_assignment.tier != 1:
            raise GovernanceViolationError(
                "DocumentTeamPlanner only accepts delegations from Tier 1 Executive."
            )
        roles = TEAM_SPECIALISTS[self.team_key]
        tasks: List[TeamAssignment] = []
        for role in roles:
            cid = f"{executive_assignment.task_id}:{self.team_key}:{role}"
            tasks.append(
                TeamAssignment(
                    task_id=cid,
                    parent_task_id=executive_assignment.task_id,
                    project_id=executive_assignment.project_id,
                    tier=3,
                    team_name="document",
                    role_key=role,
                    objective=(
                        f"[{self.team_key}/{role}] Draft/review using "
                        f"{len(research_package.findings)} research finding(s)."
                    ),
                    budget_cap_tokens=5000,
                )
            )
            executive_assignment.child_task_ids.append(cid)
        return tasks

    def apply_remediation(
        self,
        routing_order: CriticRoutingOrder,
        draft: str,
        *,
        revised_content: Optional[str] = None,
        patch_instructions: Optional[List[Dict[str, str]]] = None,
        remediation_handler: Optional[Callable[[CriticRoutingOrder, str], str]] = None,
    ) -> TeamDeliverable:
        """Apply genuine targeted remediation to a draft while enforcing the retry cap.

        Never fakes remediation with HTML comments. Requires either a remediation handler,
        explicit `revised_content`, targeted `patch_instructions`, or actionable structured
        replacements embedded in `routing_order.defects`, and verifies SHA-256 change.
        """
        if routing_order.attempt_number > routing_order.max_retries + 1:
            return TeamDeliverable(
                task_id=routing_order.target_task_id,
                team_name="document",
                role_key=self.team_key,
                status="BLOCKED",
                defects=routing_order.defects,
                error_message="CRITIC_FAIL_AFTER_2_RETRIES: Max retry limit exceeded; escalating to founder.",
            )

        prior_sha = _sha256_text(draft)
        history = self._version_history.setdefault(routing_order.target_task_id, [])
        if not history:
            history.append({"version": 1, "sha256": prior_sha, "attempt": 1})

        revised: Optional[str] = None
        addressed: List[str] = []

        if remediation_handler is not None:
            revised = remediation_handler(routing_order, draft)
            addressed = [
                str(d.get("code") or d.get("defect_id") or "DEFECT")
                for d in routing_order.defects
            ]
        elif revised_content is not None:
            revised = revised_content
            addressed = [
                str(d.get("code") or d.get("defect_id") or "DEFECT")
                for d in routing_order.defects
            ]
        elif patch_instructions:
            candidate = draft
            for patch in patch_instructions:
                target = patch.get("target")
                replacement = patch.get("replacement")
                section = patch.get("section")
                content = patch.get("content")
                if target is not None and replacement is not None and target in candidate:
                    candidate = candidate.replace(target, replacement)
                    addressed.append(patch.get("defect_id") or patch.get("code") or target[:32])
                elif section and content is not None:
                    heading = f"## {section}"
                    if heading in candidate:
                        parts = candidate.split(heading, 1)
                        candidate = f"{parts[0]}{heading}\n{content.rstrip()}\n{parts[1].lstrip()}"
                    else:
                        candidate = candidate.rstrip() + f"\n\n{heading}\n{content.rstrip()}\n"
                    addressed.append(patch.get("defect_id") or patch.get("code") or section)
            revised = candidate
        else:
            # Apply only explicit structured replacements carried on defect items.
            candidate = draft
            applied_any = False
            for defect in routing_order.defects:
                target = defect.get("target")
                replacement = defect.get("replacement")
                if target is not None and replacement is not None and str(target) in candidate:
                    candidate = candidate.replace(str(target), str(replacement))
                    addressed.append(str(defect.get("code") or defect.get("defect_id") or "DEFECT"))
                    applied_any = True
            if applied_any:
                revised = candidate

        if revised is None:
            return TeamDeliverable(
                task_id=routing_order.target_task_id,
                team_name="document",
                role_key=self.team_key,
                status="BLOCKED",
                defects=routing_order.defects,
                error_message=(
                    "NO_REMEDIATION_HANDLER_OR_CONTENT_PROVIDED: "
                    "Refusing stub remediation comment; supply remediation_handler, "
                    "revised_content, or patch_instructions."
                ),
            )

        revised_sha = _sha256_text(revised)
        if revised_sha == prior_sha:
            return TeamDeliverable(
                task_id=routing_order.target_task_id,
                team_name="document",
                role_key=self.team_key,
                status="FAILED",
                defects=routing_order.defects,
                error_message="REMEDIATION_PRODUCED_NO_MATERIAL_CHANGE: SHA-256 unchanged after edit.",
                outputs={
                    "prior_sha256": prior_sha,
                    "revised_sha256": revised_sha,
                    "material_change": False,
                },
            )

        next_version = len(history) + 1
        history.append(
            {
                "version": next_version,
                "sha256": revised_sha,
                "attempt": routing_order.attempt_number,
            }
        )

        outputs: Dict[str, Any] = {
            "revised_draft": revised,
            "attempt": routing_order.attempt_number,
            "version": next_version,
            "prior_sha256": prior_sha,
            "revised_sha256": revised_sha,
            "version_history": list(history),
            "addressed_defects": addressed,
            "material_change": True,
        }
        for entry in history:
            outputs[f"sha256_v{entry['version']}"] = entry["sha256"]

        return TeamDeliverable(
            task_id=routing_order.target_task_id,
            team_name="document",
            role_key=self.team_key,
            status="COMPLETED",
            outputs=outputs,
        )
