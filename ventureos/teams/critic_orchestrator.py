"""Tier 4 — Critic Orchestrator with independent context, specialist selection & routing (M004-R)."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Tuple

from ventureos.agents.base import GovernanceViolationError
from ventureos.teams.context_builder import RoleContext, build_role_context
from ventureos.teams.models import (
    CriticDefect,
    CriticRoutingOrder,
    CriticVerdict,
    RemediationRoute,
)
from ventureos.teams.provenance import CuratedSource, PassageBinding, verify_all_bindings

CRITIC_SPECIALISTS: Tuple[str, ...] = (
    "evidence_critic",
    "technical_critic",
    "financial_critic",
    "legal_compliance_critic",
    "cross_document_critic",
    "canonical_contract_critic",
)

CRITIC_SPECIALIST_SPECS: Dict[str, Dict[str, Any]] = {
    "evidence_critic": {
        "focus": "Citation existence, verbatim passage binding, and UNKNOWN/ASSUMED honesty.",
        "default_target_team": "research_team",
        "always_active": True,
        "read_only": True,
    },
    "technical_critic": {
        "focus": "Architecture feasibility, technical assumptions, and build-packet consistency.",
        "default_target_team": "report_creation_team",
        "always_active": False,
        "read_only": True,
    },
    "financial_critic": {
        "focus": "Quantitative reconciliation, unit economics, formulas, and currency/period integrity.",
        "default_target_team": "research_team",
        "always_active": False,
        "read_only": True,
    },
    "legal_compliance_critic": {
        "focus": "Regulated data, privacy, IP, and jurisdiction compliance disclosures.",
        "default_target_team": "research_team",
        "always_active": False,
        "read_only": True,
    },
    "cross_document_critic": {
        "focus": "Cross-artifact consistency across claims, metrics, and executive narratives.",
        "default_target_team": "report_creation_team",
        "always_active": False,
        "read_only": True,
    },
    "canonical_contract_critic": {
        "focus": "Canonical deliverable coverage, required sections, and formatting contract compliance.",
        "default_target_team": "report_creation_team",
        "always_active": True,
        "read_only": True,
    },
}

_RESEARCH_DEFECT_CODES = {
    "INVALID_PASSAGE_BINDING",
    "FABRICATED_CITATION",
    "UNSUPPORTED_VERIFIED_CLAIM",
    "MISSING_EVIDENCE",
    "OMISSION_DETECTED",
    "CONFLICTED_CLAIM",
    "SOURCE_HASH_MISMATCH",
    "FINANCIAL_RECONCILIATION_HARD_FAIL",
    "REGULATED_DATA_GAP",
}

_REPORT_DEFECT_CODES = {
    "MISSING_REQUIRED_ARTIFACT",
    "MUTATION_LOCK_VIOLATION",
    "CANONICAL_CONTRACT_DRIFT",
    "CROSS_DOCUMENT_INCONSISTENCY",
    "SCHEMA_VIOLATION",
    "FORMATTING_DEFECT",
    "PREMATURE_FACTUAL_CLAIM",
}


def select_critic_specialists(
    phase: str = "phase_0",
    domain: Optional[str] = None,
    risk_flags: Optional[List[str]] = None,
    has_quantitative_claims: bool = False,
    artifact_count: int = 1,
    is_final_packet: bool = False,
) -> List[str]:
    """Dynamically select read-only specialist Critics for a review wave."""
    active: List[str] = ["evidence_critic", "canonical_contract_critic"]
    flags = {f.lower() for f in (risk_flags or [])}
    dom = (domain or "").lower()

    if (
        phase in ("phase_3", "phase_5")
        or any(k in dom for k in ("software", "hardware", "xr", "ai", "platform", "technical", "infra"))
        or "technical_risk" in flags
    ):
        active.append("technical_critic")

    if (
        has_quantitative_claims
        or phase in ("phase_2", "phase_4")
        or flags.intersection({"financial", "financial_modeling", "pricing", "unit_economics"})
    ):
        active.append("financial_critic")

    if (
        phase == "phase_6"
        or flags.intersection({"regulated_data", "legal", "legal_ip", "compliance", "privacy", "healthcare", "fintech"})
    ):
        active.append("legal_compliance_critic")

    if is_final_packet or artifact_count > 1 or phase in ("phase_1", "phase_2", "phase_3", "phase_7"):
        active.append("cross_document_critic")

    # Preserve canonical CRITIC_SPECIALISTS order, deduplicated
    return [spec for spec in CRITIC_SPECIALISTS if spec in active]


def _classify_defect_team(code: str, critic_role: str = "") -> str:
    if code in _RESEARCH_DEFECT_CODES:
        return "research_team"
    if code in _REPORT_DEFECT_CODES:
        return "report_creation_team"
    spec = CRITIC_SPECIALIST_SPECS.get(critic_role)
    if spec:
        return str(spec["default_target_team"])
    return "report_creation_team"


class CriticOrchestrator:
    """Read-only independent Critic pulling context directly from Blackboard/sources + frozen SHA-256."""

    tier = 4
    team_name = "critic"
    MAX_RETRIES = 2  # initial attempt + 2 retries = 3 total attempts -> BLOCKED
    SPECIALISTS = CRITIC_SPECIALISTS

    def build_independent_context(
        self,
        raw_sources: List[CuratedSource],
        token_limit: int = 2000,
        *,
        frozen_artifacts: Optional[Dict[str, str]] = None,
        artifact_sha256: Optional[str] = None,
        db: Optional[Any] = None,
        project_id: Optional[str] = None,
        phase: Optional[str] = None,
    ) -> RoleContext:
        """Construct Critic context directly from curated sources + frozen artifact by SHA-256.

        NEVER uses Writer summaries as evidence (T-54 / T-60).
        """
        chunks: List[str] = [f"[{s.source_id}] {s.title}: {s.content}" for s in raw_sources]

        if db is not None and project_id is not None and artifact_sha256:
            matched_rows = [
                row
                for row in db.list_artifacts(project_id, phase=phase)
                if row.get("sha256") == artifact_sha256
            ]
            if not matched_rows:
                raise GovernanceViolationError(
                    f"Frozen artifact with SHA-256 '{artifact_sha256}' not found in Blackboard "
                    f"for project '{project_id}'."
                )
            for row in matched_rows:
                content = str(row.get("content", ""))
                actual = hashlib.sha256(content.encode("utf-8")).hexdigest()
                if actual != artifact_sha256:
                    raise GovernanceViolationError(
                        f"Blackboard artifact integrity mismatch for '{row.get('artifact_path')}': "
                        f"expected {artifact_sha256}, got {actual}."
                    )
                chunks.append(
                    f"[FROZEN_ARTIFACT {row.get('artifact_path')} sha256={artifact_sha256}] {content}"
                )
        elif frozen_artifacts:
            for path, content in sorted(frozen_artifacts.items()):
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                if artifact_sha256 and len(frozen_artifacts) == 1 and digest != artifact_sha256:
                    raise GovernanceViolationError(
                        f"Frozen artifact '{path}' SHA-256 mismatch: expected {artifact_sha256}, got {digest}."
                    )
                chunks.append(f"[FROZEN_ARTIFACT {path} sha256={digest}] {content}")

        return build_role_context(
            role_key="critic_orchestrator",
            instructions=(
                "Independently evaluate frozen artifact accuracy against curated source passages "
                "ONLY. Do not rely on Writer summaries. Remain strictly read-only and never emit phase PASS."
            ),
            untrusted_chunks=chunks,
            token_limit=token_limit,
        )

    def route_defects(
        self,
        verdict: CriticVerdict,
        attempt_number: int = 1,
        max_retries: Optional[int] = None,
    ) -> RemediationRoute:
        """Route structured Critic defects strictly to responsible planner with 2-retry cap."""
        cap = self.MAX_RETRIES if max_retries is None else max_retries
        max_attempts = cap + 1  # initial + max_retries (default: 3)

        if verdict.status == "FOUNDER_DECISION_REQUIRED":
            return RemediationRoute(
                target_team="none",
                defect_ids=[d.defect_id for d in verdict.defects],
                attempt=attempt_number,
                max_retries=cap,
                action="FOUNDER_DECISION_REQUIRED",
                reason="FOUNDER_DECISION_REQUIRED",
                artifact_sha256=verdict.artifact_sha256,
            )

        if not verdict.defects and verdict.status == "PASS_RECOMMENDED":
            return RemediationRoute(
                target_team="none",
                defect_ids=[],
                attempt=attempt_number,
                max_retries=cap,
                action="PROCEED_TO_GATE",
                reason="PASS_RECOMMENDED",
                artifact_sha256=verdict.artifact_sha256,
            )

        teams = {d.target_team for d in verdict.defects}
        if not teams:
            target_team: str = (
                verdict.target_team
                if verdict.target_team in ("research_team", "report_creation_team", "both")
                else "report_creation_team"
            )
        elif "both" in teams or ({"research_team", "report_creation_team"}.issubset(teams)):
            target_team = "both"
        else:
            target_team = next(iter(teams))

        target_specialist = next(
            (d.target_specialist for d in verdict.defects if d.target_specialist),
            None,
        )
        defect_ids = [d.defect_id for d in verdict.defects]

        if attempt_number >= max_attempts or verdict.status == "BLOCKED":
            return RemediationRoute(
                target_team=target_team,  # type: ignore[arg-type]
                target_specialist=target_specialist,
                defect_ids=defect_ids,
                attempt=attempt_number,
                max_retries=cap,
                action="BLOCKED",
                reason="CRITIC_FAIL_AFTER_2_RETRIES" if attempt_number >= max_attempts else "CRITIC_BLOCKED",
                artifact_sha256=verdict.artifact_sha256,
            )

        return RemediationRoute(
            target_team=target_team,  # type: ignore[arg-type]
            target_specialist=target_specialist,
            defect_ids=defect_ids,
            attempt=attempt_number,
            max_retries=cap,
            action="REVISE",
            reason="TARGETED_REMEDIATION_REQUIRED",
            artifact_sha256=verdict.artifact_sha256,
        )

    def evaluate_frozen_artifact(
        self,
        *,
        project_id: str,
        critic_task_id: str,
        artifact_path: str,
        artifact_sha256: str,
        frozen_artifact_content: str,
        raw_sources: List[CuratedSource],
        bindings: List[PassageBinding],
        required_terms: Optional[List[str]] = None,
        critic_role: str = "evidence_critic",
        attempt_number: int = 1,
        max_retries: Optional[int] = None,
        model_id: str = "LOCAL_DETERMINISTIC",
        runtime_mode: str = "LOCAL_DETERMINISTIC",
        read_only_violation: bool = False,
    ) -> Tuple[CriticVerdict, RemediationRoute]:
        """Independent read-only review bound to an exact frozen artifact SHA-256."""
        if read_only_violation:
            raise GovernanceViolationError(
                "CriticOrchestrator is strictly read-only; mutation attempt rejected."
            )
        if not artifact_sha256:
            raise GovernanceViolationError(
                "evaluate_frozen_artifact requires a non-empty frozen artifact_sha256."
            )
        actual_sha = hashlib.sha256(frozen_artifact_content.encode("utf-8")).hexdigest()
        if actual_sha != artifact_sha256:
            raise GovernanceViolationError(
                f"Frozen artifact SHA-256 mismatch for '{artifact_path}': "
                f"expected {artifact_sha256}, got {actual_sha}."
            )

        cap = self.MAX_RETRIES if max_retries is None else max_retries
        defects: List[CriticDefect] = []
        sources_by_id = {s.source_id: s for s in raw_sources}

        bad_claims = verify_all_bindings(bindings, sources_by_id)
        for cid in bad_claims:
            defects.append(
                CriticDefect(
                    defect_id=f"{critic_task_id}-BIND-{len(defects) + 1}",
                    code="INVALID_PASSAGE_BINDING",
                    severity="HIGH",
                    message=f"Claim '{cid}' passage binding failed SHA-256/verbatim check.",
                    critic_role=critic_role,
                    target_team="research_team",
                    target_specialist="fact_checker",
                    artifact_path=artifact_path,
                    artifact_sha256=artifact_sha256,
                    claim_id=cid,
                )
            )

        for term in required_terms or []:
            if term not in frozen_artifact_content:
                defects.append(
                    CriticDefect(
                        defect_id=f"{critic_task_id}-OMIT-{len(defects) + 1}",
                        code="OMISSION_DETECTED",
                        severity="HIGH",
                        message=f"Required evidence term '{term}' missing from frozen artifact '{artifact_path}'.",
                        critic_role=critic_role,
                        target_team="research_team",
                        target_specialist="market_researcher",
                        artifact_path=artifact_path,
                        artifact_sha256=artifact_sha256,
                    )
                )

        if not defects:
            status = "PASS_RECOMMENDED"
        elif attempt_number >= cap + 1:
            status = "BLOCKED"
        else:
            status = "REVISE"

        primary_team = _classify_defect_team(defects[0].code, critic_role) if defects else "report_creation_team"
        verdict = CriticVerdict(
            verdict_id=f"{critic_task_id}-verdict",
            status=status,  # type: ignore[arg-type]
            artifact_sha256=artifact_sha256,
            artifact_path=artifact_path,
            critic_role=critic_role,
            target_team=primary_team,
            defects=defects,
            read_only_verified=True,
            model_id=model_id,
            runtime_mode=runtime_mode,
            checked_artifacts=[artifact_path],
            attempt_number=attempt_number,
            summary=(
                f"Critic ({critic_role}) evaluated frozen artifact {artifact_path} "
                f"({artifact_sha256[:12]}...) -> {status} ({len(defects)} defect(s))."
            ),
        )
        route = self.route_defects(verdict, attempt_number=attempt_number, max_retries=cap)
        return verdict, route

    def review(
        self,
        project_id: str,
        critic_task_id: str,
        target_team_planner: str,
        target_task_id: str,
        writer_summary: str,
        raw_sources: List[CuratedSource],
        bindings: List[PassageBinding],
        required_terms: List[str] | None = None,
        attempt_number: int = 1,
        *,
        artifact_sha256: Optional[str] = None,
        frozen_artifact_content: Optional[str] = None,
        critic_role: str = "evidence_critic",
    ) -> CriticRoutingOrder:
        """Independently detect omissions and broken passage bindings.

        Backwards-compatible with M004 tests; when `frozen_artifact_content` is
        provided it takes strict precedence over `writer_summary`.
        """
        evaluated_text = frozen_artifact_content if frozen_artifact_content is not None else writer_summary
        computed_sha = artifact_sha256 or hashlib.sha256(evaluated_text.encode("utf-8")).hexdigest()
        defects: List[Dict[str, Any]] = []
        sources_by_id = {s.source_id: s for s in raw_sources}

        # Check passage bindings directly against curated sources
        bad_claims = verify_all_bindings(bindings, sources_by_id)
        for cid in bad_claims:
            did = f"{critic_task_id}-BIND-{len(defects) + 1}"
            defects.append(
                {
                    "defect_id": did,
                    "code": "INVALID_PASSAGE_BINDING",
                    "claim_id": cid,
                    "target_team": "research_team",
                    "target_specialist": "fact_checker",
                    "critic_role": critic_role,
                    "message": f"Claim '{cid}' passage binding failed SHA-256/verbatim check.",
                }
            )

        # Detect omissions present in independent context that artifact/summary dropped
        for term in required_terms or []:
            if term not in evaluated_text:
                did = f"{critic_task_id}-OMIT-{len(defects) + 1}"
                defects.append(
                    {
                        "defect_id": did,
                        "code": "OMISSION_DETECTED",
                        "term": term,
                        "target_team": "research_team",
                        "target_specialist": "market_researcher",
                        "critic_role": critic_role,
                        "message": f"Required evidence term '{term}' missing from reviewed content.",
                    }
                )

        if attempt_number >= self.MAX_RETRIES + 1:
            status = "BLOCKED"
            action = "BLOCKED"
        elif defects:
            status = "REVISE"
            action = "REVISE"
        else:
            status = "PASS_RECOMMENDED"
            action = "PROCEED_TO_GATE"

        defect_ids = [str(d["defect_id"]) for d in defects]
        target_specialist = next(
            (str(d["target_specialist"]) for d in defects if d.get("target_specialist")),
            None,
        )

        return CriticRoutingOrder(
            project_id=project_id,
            critic_task_id=critic_task_id,
            target_team_planner=target_team_planner,
            target_task_id=target_task_id,
            defects=defects,
            attempt_number=attempt_number,
            max_retries=self.MAX_RETRIES,
            artifact_sha256=computed_sha,
            target_specialist=target_specialist,
            defect_ids=defect_ids,
            action=action,
            status=status,
        )
