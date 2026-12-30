"""Deterministic Workflow Engine: sole authority for phase PASS/BLOCKED transitions (M004-R)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError
from ventureos.agents.critic import IndependentCriticAdapter, compute_artifact_bundle_sha256
from ventureos.agents.editor import EditorAdapter
from ventureos.agents.executive import ExecutiveAdapter
from ventureos.agents.research import (
    FactCheckerAdapter,
    OpposingViewAdapter,
    ResearcherAdapter,
)
from ventureos.agents.writer import DocumentPlannerAdapter, WriterAdapter
from ventureos.db.blackboard import BlackboardDB
from ventureos.experts.resolver import resolve_experts_and_skills
from ventureos.qa.evidence_gate import (
    DocumentReadiness,
    EvidenceClaim,
    EvidenceClassification,
    evaluate_evidence_claims,
)
from ventureos.qa.fact_integrity import FactIntegrityResult, ProtectedFact, validate_fact_integrity
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    CitationRecord,
    EventRecord,
    ManifestItem,
)
from ventureos.skills.registry import SkillRegistry
from ventureos.teams.models import CriticVerdict, PhaseGateDecision

PHASE_ORDER = [
    "phase_0",
    "phase_1",
    "phase_2",
    "phase_3",
    "phase_4",
    "phase_5",
    "phase_6",
    "phase_7",
]

PHASE_BUNDLE_SENTINEL = "__phase_bundle__"


class PhaseTransitionError(ValueError):
    """Raised on illegal phase transitions (e.g. skipping a phase)."""


def _classify_raw_claim(raw: Dict[str, Any]) -> EvidenceClassification:
    """Map raw claim dicts into EvidenceClassification without upgrading non-verified inputs."""
    ev_raw = str(raw.get("evidence_class") or raw.get("classification") or "UNKNOWN").upper()
    if ev_raw == "VERIFIED":
        return EvidenceClassification.VERIFIED
    if ev_raw == "FOUNDER_INPUT":
        return EvidenceClassification.FOUNDER_INPUT
    if ev_raw == "CONFLICTED":
        return EvidenceClassification.CONFLICTED
    if ev_raw in ("ASSUMED", "INFERRED"):
        return EvidenceClassification.ASSUMED
    if ev_raw == "SUPPORTED":
        # Never silently upgrade SUPPORTED to VERIFIED; treat as FOUNDER_INPUT/ASSUMED depending on source
        return EvidenceClassification.FOUNDER_INPUT if raw.get("source_type") == "user_artifact" else EvidenceClassification.ASSUMED
    return EvidenceClassification.UNKNOWN


def _evaluate_raw_claims(claims: List[Dict[str, Any]]) -> List[str]:
    """Run deterministic evidence gate on raw claim dictionaries and return blocking defects."""
    if not claims:
        return []
    ev_claims: List[EvidenceClaim] = []
    for idx, c in enumerate(claims, start=1):
        cid = str(c.get("claim_id") or f"CLM-{idx:03d}")
        ev_class = _classify_raw_claim(c)
        cits = c.get("citation_ids") or []
        cit_id = c.get("citation_id") or (cits[0] if cits else None)
        ev_claims.append(
            EvidenceClaim(
                claim_id=cid,
                text=str(c.get("text") or ""),
                classification=ev_class,
                source_ref=c.get("source_ref"),
                citation_id=cit_id,
                is_quantitative=bool(c.get("is_quantitative", False)),
                conflicts_with=list(c.get("conflicts_with") or []),
            )
        )
    res = evaluate_evidence_claims(ev_claims)
    if res.readiness in (DocumentReadiness.EVIDENCE_INCOMPLETE, DocumentReadiness.REVIEW_REQUIRED):
        return list(res.defects)
    return []


class WorkflowEngine:
    """Orchestrates VentureOS workflow gates with bounded retries, SHA-256 binding, and idempotency."""

    MAX_CRITIC_RETRIES = 2  # initial attempt + 2 retries = 3 total attempts -> BLOCKED

    def __init__(self, db: BlackboardDB, skill_registry: Optional[SkillRegistry] = None) -> None:
        self.db = db
        self.skill_registry = skill_registry or SkillRegistry()
        self.executive = ExecutiveAdapter()
        self.researcher = ResearcherAdapter()
        self.opposing_view = OpposingViewAdapter()
        self.fact_checker = FactCheckerAdapter()
        self.document_planner = DocumentPlannerAdapter()
        self.writer = WriterAdapter()
        self.editor = EditorAdapter()
        self.critic = IndependentCriticAdapter()

    def _resolve_writer_skill_id(self) -> str:
        """Return an authorized skill_id for the Writer role, failing closed if none exist."""
        for candidate in ("structured_markdown_authoring", "phase_0_drafting"):
            if self.skill_registry.authorize(candidate, "writer"):
                return candidate
        for skill in self.skill_registry.list_all():
            if "writer" in skill.compatible_expert_roles:
                return skill.skill_id
        raise GovernanceViolationError("No authorized drafting skill registered for role 'writer'.")

    def _has_phase_passed(self, project_id: str, phase: str) -> bool:
        """Parse PHASE_GATE_DECIDED event JSON cleanly to verify prior phase PASS (DEF-03)."""
        events = self.db.list_events(project_id)
        for event in events:
            if event.get("action") != "PHASE_GATE_DECIDED":
                continue
            try:
                payload = json.loads(event.get("payload_json") or "{}")
            except (TypeError, ValueError):
                continue
            if (
                isinstance(payload, dict)
                and payload.get("phase") == phase
                and payload.get("status") == "PASS"
            ):
                return True
        return False

    def transition_phase(self, project_id: str, current_phase: str, target_phase: str) -> None:
        """Enforce strict sequential Phase 0 -> 7 ordering (T-07)."""
        if current_phase not in PHASE_ORDER or target_phase not in PHASE_ORDER:
            raise PhaseTransitionError(f"Unknown phase transition: {current_phase} -> {target_phase}")
        cur_idx = PHASE_ORDER.index(current_phase)
        tgt_idx = PHASE_ORDER.index(target_phase)
        if tgt_idx != cur_idx + 1:
            raise PhaseTransitionError(
                f"Illegal phase skip: cannot transition from {current_phase} to {target_phase}."
            )
        with self.db._write_tx() as conn:
            conn.execute(
                "UPDATE projects SET phase = ? WHERE id = ?",
                (target_phase, project_id),
            )
            self.db.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="workflow_engine",
                    action="PHASE_TRANSITION",
                    payload={"from": current_phase, "to": target_phase},
                )
            )

    def execute_authorized_skill(
        self,
        adapter: Any,
        task: AgentTask,
    ) -> AgentResult:
        """Verify skill authorization before executing any adapter (T-21)."""
        if task.skill_id and not self.skill_registry.authorize(task.skill_id, adapter.role_key):
            raise GovernanceViolationError(
                f"Role '{adapter.role_key}' is not authorized to execute skill '{task.skill_id}'."
            )

        idem_key = task.idempotency_key or task.compute_idempotency_key()
        existing = self.db.get_task_result_by_idempotency_key(task.project_id, idem_key)
        if existing is not None:
            return AgentResult.model_validate(existing)

        task = task.model_copy(update={"idempotency_key": idem_key})
        result = adapter.execute(task)

        self.db.save_task_execution(
            project_id=task.project_id,
            task=task.model_dump(),
            result=result.model_dump(),
            idempotency_key=idem_key,
        )
        return result

    def _verify_fact_integrity_input(
        self,
        protected_facts: Any,
        candidate_facts: Optional[List[ProtectedFact]] = None,
    ) -> Tuple[bool, List[str]]:
        if protected_facts is None:
            return True, []
        if isinstance(protected_facts, FactIntegrityResult):
            return protected_facts.ok, [d.get("message", str(d)) for d in protected_facts.defects]
        if isinstance(protected_facts, dict) and "baseline" in protected_facts and "candidate" in protected_facts:
            base = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in protected_facts["baseline"]
            ]
            cand = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in protected_facts["candidate"]
            ]
            res = validate_fact_integrity(base, cand)
            return res.ok, [d.get("message", str(d)) for d in res.defects]
        if isinstance(protected_facts, tuple) and len(protected_facts) == 2:
            base_raw, cand_raw = protected_facts
            base = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in base_raw
            ]
            cand = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in cand_raw
            ]
            res = validate_fact_integrity(base, cand)
            return res.ok, [d.get("message", str(d)) for d in res.defects]
        if isinstance(protected_facts, list):
            if not protected_facts:
                return True, []
            if candidate_facts is None:
                return False, ["FACT_INTEGRITY_CANDIDATE_MISSING: baseline protected_facts supplied without candidate_facts."]
            base = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in protected_facts
            ]
            cand = [
                f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
                for f in candidate_facts
            ]
            res = validate_fact_integrity(base, cand)
            return res.ok, [d.get("message", str(d)) for d in res.defects]
        return False, ["FACT_INTEGRITY_INVALID_INPUT"]

    def evaluate_phase_gate(
        self,
        project_id: str,
        phase: str,
        artifact_path: str,
        artifact_sha256: str,
        critic_verdict: Optional[CriticVerdict | Dict[str, Any]],
        protected_facts: Optional[Any] = None,
        evidence_errors: Optional[List[str]] = None,
        is_final_packet: bool = False,
        *,
        candidate_facts: Optional[List[ProtectedFact]] = None,
        critic_attempts: Optional[int] = None,
        persist_event: bool = True,
        advance_phase: bool = False,
        packet_dir: Optional[str | Path] = None,
    ) -> PhaseGateDecision:
        """SOLE authoritative deterministic gate allowed to persist PHASE_GATE_DECIDED: PASS.

        Rejects missing artifacts, hash mismatches, stale Critic verdicts, raw Critic 'PASS'
        spoofing, non-read-only Critic verdicts, evidence defects, mutation-lock violations,
        and failing final packet checks.
        """
        blockers: List[str] = []
        checks: Dict[str, bool] = {}

        # 1. Phase valid
        phase_ok = phase in PHASE_ORDER
        checks["phase_valid"] = phase_ok
        if not phase_ok:
            blockers.append(f"INVALID_PHASE: '{phase}' is not in PHASE_ORDER.")

        # 2. Artifact existence & exact SHA-256 verification against Blackboard
        artifact_ok = False
        if not artifact_sha256:
            blockers.append("MISSING_ARTIFACT_SHA256: Gate requires a non-empty frozen artifact SHA-256.")
        elif artifact_path == PHASE_BUNDLE_SENTINEL:
            rows = self.db.list_artifacts(project_id, phase=phase)
            if not rows:
                blockers.append(f"MISSING_PHASE_ARTIFACTS: No artifacts persisted for '{project_id}'/{phase}.")
            else:
                by_path: Dict[str, str] = {}
                for row in rows:
                    by_path[str(row["artifact_path"])] = str(row["content"])
                actual_bundle = compute_artifact_bundle_sha256(by_path)
                if actual_bundle == artifact_sha256:
                    artifact_ok = True
                else:
                    # Also handle case where multiple versions exist: verify against latest per path
                    blockers.append(
                        f"ARTIFACT_BUNDLE_SHA256_MISMATCH: expected {artifact_sha256}, persisted bundle is {actual_bundle}."
                    )
        else:
            rows = self.db.list_artifacts(project_id, phase=phase)
            matched = [
                r for r in rows
                if r.get("artifact_path") == artifact_path and r.get("sha256") == artifact_sha256
            ]
            if not matched:
                blockers.append(
                    f"ARTIFACT_NOT_FOUND: '{artifact_path}' with SHA-256 '{artifact_sha256}' not found in Blackboard."
                )
            else:
                content = str(matched[0].get("content", ""))
                actual_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
                if actual_sha != artifact_sha256:
                    blockers.append(
                        f"ARTIFACT_SHA256_TAMPERED: stored content hash {actual_sha} != {artifact_sha256}."
                    )
                else:
                    artifact_ok = True
        checks["artifact_exists"] = artifact_ok

        # 3. Evidence gate
        ev_errors = list(evidence_errors) if evidence_errors is not None else []
        if evidence_errors is None and hasattr(self.db, "list_claims"):
            persisted_claims = self.db.list_claims(project_id, phase=phase)
            if persisted_claims:
                raw_claims = [c.model_dump() for c in persisted_claims]
                ev_errors = _evaluate_raw_claims(raw_claims)
        ev_ok = len(ev_errors) == 0
        checks["evidence_gate"] = ev_ok
        if not ev_ok:
            for err in ev_errors:
                blockers.append(f"EVIDENCE_GATE_FAIL: {err}")

        # 4. Fact integrity / mutation lock
        fi_ok, fi_errors = self._verify_fact_integrity_input(protected_facts, candidate_facts)
        checks["fact_integrity"] = fi_ok
        if not fi_ok:
            for err in fi_errors:
                blockers.append(f"FACT_INTEGRITY_FAIL: {err}")

        # 5. Critic verdict checks (must be non-stale, read-only, PASS_RECOMMENDED, zero defects)
        verdict_obj: Optional[CriticVerdict] = None
        verdict_status: Optional[str] = None
        if critic_verdict is None:
            checks["critic_verdict_present"] = False
            checks["critic_verdict_status"] = False
            checks["critic_sha256_match"] = False
            checks["critic_read_only"] = False
            checks["critic_zero_defects"] = False
            blockers.append("MISSING_CRITIC_VERDICT: Independent Critic verdict is required before PASS.")
        elif isinstance(critic_verdict, dict):
            raw_status = critic_verdict.get("status")
            verdict_status = str(raw_status) if raw_status is not None else None
            if verdict_status == "PASS":
                checks["critic_verdict_present"] = True
                checks["critic_verdict_status"] = False
                checks["critic_sha256_match"] = critic_verdict.get("artifact_sha256") == artifact_sha256
                checks["critic_read_only"] = bool(critic_verdict.get("read_only_verified", False))
                checks["critic_zero_defects"] = len(critic_verdict.get("defects") or []) == 0
                blockers.append(
                    "CRITIC_CANNOT_EMIT_PHASE_PASS: Critic must emit 'PASS_RECOMMENDED', never 'PASS'."
                )
            else:
                try:
                    verdict_obj = CriticVerdict.model_validate(critic_verdict)
                except Exception as exc:
                    checks["critic_verdict_present"] = False
                    checks["critic_verdict_status"] = False
                    checks["critic_sha256_match"] = False
                    checks["critic_read_only"] = False
                    checks["critic_zero_defects"] = False
                    blockers.append(f"INVALID_CRITIC_VERDICT: {exc}")
        else:
            verdict_obj = critic_verdict

        if verdict_obj is not None:
            verdict_status = verdict_obj.status
            checks["critic_verdict_present"] = True
            status_ok = verdict_obj.status == "PASS_RECOMMENDED"
            checks["critic_verdict_status"] = status_ok
            if not status_ok:
                blockers.append(
                    f"CRITIC_NOT_PASS_RECOMMENDED: Critic verdict status is '{verdict_obj.status}'."
                )

            sha_ok = bool(artifact_sha256) and verdict_obj.artifact_sha256 == artifact_sha256
            checks["critic_sha256_match"] = sha_ok
            if not sha_ok:
                blockers.append(
                    f"STALE_CRITIC_VERDICT: verdict artifact_sha256 '{verdict_obj.artifact_sha256}' "
                    f"!= current artifact_sha256 '{artifact_sha256}'."
                )

            ro_ok = verdict_obj.read_only_verified is True
            checks["critic_read_only"] = ro_ok
            if not ro_ok:
                blockers.append("CRITIC_READ_ONLY_NOT_VERIFIED: Critic verdict did not verify read-only execution.")

            defects_ok = len(verdict_obj.defects) == 0
            checks["critic_zero_defects"] = defects_ok
            if not defects_ok:
                blockers.append(
                    f"CRITIC_DEFECTS_OPEN: {len(verdict_obj.defects)} unresolved Critic defect(s)."
                )

        # 6. Final packet checker (only required for final packet export / Phase 7)
        if is_final_packet:
            if packet_dir is None:
                checks["packet_checker"] = False
                blockers.append("FINAL_PACKET_DIR_REQUIRED: packet_dir must be supplied when is_final_packet=True.")
            else:
                from ventureos.qa.packet_checker import run_packet_checker

                pkt_path = Path(packet_dir)
                report_path = pkt_path / "qa" / "check_report.json"
                pkt_res = run_packet_checker(pkt_path, report_path)
                checks["packet_checker"] = bool(pkt_res.passed)
                if not pkt_res.passed:
                    blockers.append(f"PACKET_CHECKER_FAILED: exit_code={pkt_res.exit_code}")

        gate_status = "PASS" if not blockers else "BLOCKED"
        decision = PhaseGateDecision(
            status=gate_status,  # type: ignore[arg-type]
            phase=phase,
            artifact_sha256=artifact_sha256,
            deterministic_checks=checks,
            critic_verdict_status=verdict_status,
            blockers=blockers,
            project_id=project_id,
            artifact_path=artifact_path,
        )

        if persist_event:
            event_payload: Dict[str, Any] = {
                "phase": phase,
                "status": gate_status,
                "artifact_path": artifact_path,
                "artifact_sha256": artifact_sha256,
                "deterministic_checks": checks,
                "critic_verdict_status": verdict_status,
                "defect_count": len(verdict_obj.defects) if verdict_obj is not None else 0,
                "blockers": blockers,
            }
            if critic_attempts is not None:
                event_payload["critic_attempts"] = critic_attempts
            self.db.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="workflow_engine",
                    action="PHASE_GATE_DECIDED",
                    payload=event_payload,
                )
            )

        if gate_status == "PASS" and advance_phase and phase_ok:
            idx = PHASE_ORDER.index(phase)
            if idx > 0:
                proj = self.db.get_project(project_id)
                expected_prev = PHASE_ORDER[idx - 1]
                if proj and proj.get("phase") == expected_prev:
                    self.transition_phase(project_id, expected_prev, phase)

        return decision

    def run_phase_0(
        self,
        project_id: str,
        manifest: List[ManifestItem],
        contract: CanonicalArtifactContract,
        claims: List[Dict[str, Any]],
        required_capabilities: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run the full Phase 0 end-to-end deterministic workflow with authorized Critic & gate."""
        plan = resolve_experts_and_skills(
            project_id=project_id,
            phase="phase_0",
            manifest=manifest,
            contract=contract,
            skill_registry=self.skill_registry,
            required_capabilities=required_capabilities,
        )

        # Record expert and skill resolution in Blackboard audit trail (T-24)
        self.db.append_event(
            EventRecord(
                project_id=project_id,
                actor="workflow_engine",
                action="EXPERTS_AND_SKILLS_RESOLVED",
                payload=plan.model_dump(),
            )
        )

        # T-22: Missing mandatory capability blocks execution
        if plan.missing_mandatory_capabilities:
            return {
                "phase": "phase_0",
                "status": "BLOCKED",
                "reason": "MISSING_MANDATORY_CAPABILITY",
                "missing_capabilities": plan.missing_mandatory_capabilities,
                "plan": plan.model_dump(),
            }

        # Tier 1: Executive (delegates ONLY to team planners)
        exec_res = self.execute_authorized_skill(
            self.executive,
            AgentTask(
                task_id=f"{project_id}-p0-exec",
                project_id=project_id,
                phase="phase_0",
                role_key="executive",
                expert_id="executive_director",
                skill_id="research_question_planning",
                deliverable="phase_0_task_plan",
                inputs={"claim_count": len(claims)},
            ),
        )

        # Tier 2: Researcher -> Opposing View -> Fact Checker
        res_res = self.execute_authorized_skill(
            self.researcher,
            AgentTask(
                task_id=f"{project_id}-p0-research",
                project_id=project_id,
                phase="phase_0",
                role_key="researcher",
                expert_id="researcher",
                skill_id="evidence_classification",
                deliverable="phase_0_research_findings",
                inputs={"claims": claims},
            ),
        )

        for cit in res_res.outputs.get("citations", []):
            self.db.save_citation_if_new(
                project_id,
                CitationRecord(
                    citation_id=cit["citation_id"],
                    claim_id=cit["claim_id"],
                    source_type=cit["source_type"],
                    url_or_ref=cit["url_or_ref"],
                    verification_status=cit["verification_status"],
                    exact_note=cit["exact_note"],
                ),
            )

        opp_res = self.execute_authorized_skill(
            self.opposing_view,
            AgentTask(
                task_id=f"{project_id}-p0-opposing",
                project_id=project_id,
                phase="phase_0",
                role_key="opposing_view",
                expert_id="opposing_view",
                skill_id="opposing_view_analysis",
                deliverable="phase_0_opposing_challenges",
                inputs={"classified_claims": res_res.outputs.get("classified_claims", [])},
            ),
        )

        fc_res = self.execute_authorized_skill(
            self.fact_checker,
            AgentTask(
                task_id=f"{project_id}-p0-factcheck",
                project_id=project_id,
                phase="phase_0",
                role_key="fact_checker",
                expert_id="fact_checker",
                skill_id="citation_validation",
                deliverable="phase_0_citation_check",
                inputs={
                    "classified_claims": res_res.outputs.get("classified_claims", []),
                    "citations": res_res.outputs.get("citations", []),
                },
            ),
        )

        # Tier 3: Document Planner -> Writer (with valid skill_id) -> Editor
        dp_res = self.execute_authorized_skill(
            self.document_planner,
            AgentTask(
                task_id=f"{project_id}-p0-docplan",
                project_id=project_id,
                phase="phase_0",
                role_key="document_planner",
                expert_id="document_planner",
                skill_id="document_planning",
                deliverable="phase_0_artifact_plan",
                inputs={},
            ),
        )

        writer_skill_id = self._resolve_writer_skill_id()
        wri_res = self.execute_authorized_skill(
            self.writer,
            AgentTask(
                task_id=f"{project_id}-p0-writer",
                project_id=project_id,
                phase="phase_0",
                role_key="writer",
                expert_id="writer",
                skill_id=writer_skill_id,
                deliverable="phase_0_draft_artifacts",
                inputs={
                    "classified_claims": res_res.outputs.get("classified_claims", []),
                    "gaps": res_res.outputs.get("gaps", []),
                    "citations": res_res.outputs.get("citations", []),
                    "opposing_challenges": opp_res.outputs.get("opposing_challenges", []),
                },
            ),
        )

        edi_res = self.execute_authorized_skill(
            self.editor,
            AgentTask(
                task_id=f"{project_id}-p0-editor",
                project_id=project_id,
                phase="phase_0",
                role_key="editor",
                expert_id="editor",
                skill_id="fact_mutation_check",
                deliverable="phase_0_edited_artifacts",
                inputs={"artifacts": wri_res.outputs.get("artifacts", {})},
            ),
        )

        artifacts: Dict[str, str] = dict(edi_res.outputs.get("artifacts", {}))
        artifact_sha256_map: Dict[str, str] = {}
        for path, content in sorted(artifacts.items()):
            digest = self.db.save_artifact_idempotent(
                project_id=project_id,
                phase="phase_0",
                artifact_path=path,
                content=content,
                qa_status="DRAFT_PENDING_QA",
            )
            artifact_sha256_map[path] = digest
        bundle_sha256 = compute_artifact_bundle_sha256(artifacts)

        # Tier 4: Critic via execute_authorized_skill (bounded retries -> BLOCKED)
        defects: List[Dict[str, Any]] = []
        attempts = 0
        critic_res: Optional[AgentResult] = None
        critic_verdict: Optional[CriticVerdict] = None

        for attempt in range(self.MAX_CRITIC_RETRIES + 1):
            attempts = attempt + 1
            critic_res = self.execute_authorized_skill(
                self.critic,
                AgentTask(
                    task_id=f"{project_id}-p0-critic-a{attempts}",
                    project_id=project_id,
                    phase="phase_0",
                    role_key="critic",
                    expert_id="independent_critic",
                    skill_id="artifact_quality_review",
                    deliverable="phase_0_critic_review",
                    inputs={
                        "artifacts": artifacts,
                        "artifact_sha256": bundle_sha256,
                        "artifact_sha256_map": artifact_sha256_map,
                        "attempt_number": attempts,
                    },
                ),
            )
            defects = list(critic_res.defects)
            raw_verdict = critic_res.outputs.get("critic_verdict")
            critic_verdict = CriticVerdict.model_validate(raw_verdict) if raw_verdict else None
            if critic_res.status == "PASS_RECOMMENDED":
                break

        evidence_errors = _evaluate_raw_claims(res_res.outputs.get("classified_claims", []))
        gate_decision = self.evaluate_phase_gate(
            project_id=project_id,
            phase="phase_0",
            artifact_path=PHASE_BUNDLE_SENTINEL,
            artifact_sha256=bundle_sha256,
            critic_verdict=critic_verdict,
            evidence_errors=evidence_errors,
            critic_attempts=attempts,
            persist_event=True,
            advance_phase=False,
        )

        return {
            "phase": "phase_0",
            "status": gate_decision.status,
            "critic_attempts": attempts,
            "defects": defects,
            "blockers": gate_decision.blockers,
            "artifact_sha256": bundle_sha256,
            "gate_decision": gate_decision.model_dump(),
            "plan": plan.model_dump(),
            "artifacts": artifacts,
            "opposing_challenges": opp_res.outputs.get("opposing_challenges", []),
            "fact_check": fc_res.outputs,
            "document_plan": dp_res.outputs,
            "executive_output": exec_res.outputs,
        }

    def run_phase(
        self,
        project_id: str,
        phase: str,
        manifest: List[ManifestItem],
        contract: CanonicalArtifactContract,
        claims: List[Dict[str, Any]],
        required_capabilities: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Generalized sequential runner for phase_0 through phase_3 (no hardcoded PASS)."""
        if phase == "phase_0":
            return self.run_phase_0(
                project_id=project_id,
                manifest=manifest,
                contract=contract,
                claims=claims,
                required_capabilities=required_capabilities,
            )

        if phase not in ("phase_1", "phase_2", "phase_3"):
            raise PhaseTransitionError(f"Unsupported phase: {phase}")

        prev_phase = PHASE_ORDER[PHASE_ORDER.index(phase) - 1]
        if not self._has_phase_passed(project_id, prev_phase):
            raise PhaseTransitionError(
                f"Cannot execute {phase}: prerequisite {prev_phase} has not PASSED."
            )

        from ventureos.export.packet import assemble_phase_documents

        artifacts = assemble_phase_documents(project_id, phase, claims)
        artifact_sha256_map: Dict[str, str] = {}
        for path, content in sorted(artifacts.items()):
            digest = self.db.save_artifact_idempotent(
                project_id=project_id,
                phase=phase,
                artifact_path=path,
                content=content,
                qa_status="DRAFT_PENDING_QA",
            )
            artifact_sha256_map[path] = digest
        bundle_sha256 = compute_artifact_bundle_sha256(artifacts)

        critic_res = self.execute_authorized_skill(
            self.critic,
            AgentTask(
                task_id=f"{project_id}-{phase}-critic-a1",
                project_id=project_id,
                phase=phase,
                role_key="critic",
                expert_id="independent_critic",
                skill_id="artifact_quality_review",
                deliverable=f"{phase}_critic_review",
                inputs={
                    "artifacts": artifacts,
                    "artifact_sha256": bundle_sha256,
                    "artifact_sha256_map": artifact_sha256_map,
                    "required_artifacts": sorted(artifacts.keys()),
                    "attempt_number": 1,
                },
            ),
        )
        raw_verdict = critic_res.outputs.get("critic_verdict")
        critic_verdict = CriticVerdict.model_validate(raw_verdict) if raw_verdict else None
        evidence_errors = _evaluate_raw_claims(claims)

        gate_decision = self.evaluate_phase_gate(
            project_id=project_id,
            phase=phase,
            artifact_path=PHASE_BUNDLE_SENTINEL,
            artifact_sha256=bundle_sha256,
            critic_verdict=critic_verdict,
            evidence_errors=evidence_errors,
            critic_attempts=1,
            persist_event=True,
            advance_phase=True,
        )

        return {
            "phase": phase,
            "status": gate_decision.status,
            "blockers": gate_decision.blockers,
            "artifact_sha256": bundle_sha256,
            "gate_decision": gate_decision.model_dump(),
            "artifacts": artifacts,
        }
