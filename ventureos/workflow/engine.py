"""Deterministic Workflow Engine: sole authority for phase PASS/BLOCKED transitions."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError
from ventureos.agents.critic import IndependentCriticAdapter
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
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    CitationRecord,
    EventRecord,
    ManifestItem,
)
from ventureos.skills.registry import SkillRegistry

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


class PhaseTransitionError(ValueError):
    """Raised on illegal phase transitions (e.g. skipping a phase)."""


class WorkflowEngine:
    """Orchestrates M002 Phase 0 workflow with bounded retries and idempotency."""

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
        with self.db._conn:
            self.db._conn.execute(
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

    def run_phase_0(
        self,
        project_id: str,
        manifest: List[ManifestItem],
        contract: CanonicalArtifactContract,
        claims: List[Dict[str, Any]],
        required_capabilities: Optional[List[str]] = None,
        inject_critic_defects: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Run the full Phase 0 end-to-end deterministic workflow."""
        plan = resolve_experts_and_skills(
            project_id=project_id,
            phase="phase_0",
            manifest=manifest,
            contract=contract,
            skill_registry=self.skill_registry,
            required_capabilities=required_capabilities,
        )

        # Record expert and skill resolution in Blackboard audit trail (T-24)
        with self.db._conn:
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

        # Tier 1: Executive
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

        # Tier 3: Document Planner -> Writer -> Editor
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

        wri_res = self.execute_authorized_skill(
            self.writer,
            AgentTask(
                task_id=f"{project_id}-p0-writer",
                project_id=project_id,
                phase="phase_0",
                role_key="writer",
                expert_id="writer",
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

        # Tier 4: Critic loop (initial + max 2 retries -> BLOCKED)
        defects: List[Dict[str, Any]] = []
        attempts = 0
        final_status = "BLOCKED"
        critic_res: Optional[AgentResult] = None

        for attempt in range(self.MAX_CRITIC_RETRIES + 1):
            attempts = attempt + 1
            critic_res = self.critic.execute(
                AgentTask(
                    task_id=f"{project_id}-p0-critic-a{attempts}",
                    project_id=project_id,
                    phase="phase_0",
                    role_key="critic",
                    expert_id="independent_critic",
                    skill_id="artifact_quality_review",
                    deliverable="phase_0_critic_review",
                    inputs={
                        "artifacts": edi_res.outputs.get("artifacts", {}),
                        "inject_defects": list(inject_critic_defects or []),
                    },
                )
            )
            defects = list(critic_res.defects)
            if critic_res.status == "PASS":
                final_status = "PASS"
                break
            final_status = "BLOCKED"

        # Persist artifacts (idempotent)
        for path, content in edi_res.outputs.get("artifacts", {}).items():
            self.db.save_artifact_idempotent(
                project_id=project_id,
                phase="phase_0",
                artifact_path=path,
                content=content,
                qa_status=final_status,
            )

        with self.db._conn:
            self.db.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="workflow_engine",
                    action="PHASE_GATE_DECIDED",
                    payload={
                        "phase": "phase_0",
                        "status": final_status,
                        "critic_attempts": attempts,
                        "defect_count": len(defects),
                    },
                )
            )

        return {
            "phase": "phase_0",
            "status": final_status,
            "critic_attempts": attempts,
            "defects": defects,
            "plan": plan.model_dump(),
            "artifacts": edi_res.outputs.get("artifacts", {}),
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
        """Generalized sequential runner for phase_0 through phase_3 (M003 v1.1)."""
        if phase == "phase_0":
            return self.run_phase_0(
                project_id=project_id,
                manifest=manifest,
                contract=contract,
                claims=claims,
                required_capabilities=required_capabilities,
            )

        if phase not in ("phase_1", "phase_2", "phase_3"):
            raise PhaseTransitionError(f"Unsupported phase in M003: {phase}")

        prev_phase = PHASE_ORDER[PHASE_ORDER.index(phase) - 1]
        events = self.db.list_events(project_id)
        prev_passed = any(
            e["action"] == "PHASE_GATE_DECIDED"
            and f'"phase": "{prev_phase}"' in e["payload_json"]
            and '"status": "PASS"' in e["payload_json"]
            for e in events
        )
        if not prev_passed:
            raise PhaseTransitionError(
                f"Cannot execute {phase}: prerequisite {prev_phase} has not PASSED."
            )

        from ventureos.export.packet import assemble_phase_documents

        artifacts = assemble_phase_documents(project_id, phase, claims)
        for path, content in artifacts.items():
            self.db.save_artifact_idempotent(
                project_id=project_id,
                phase=phase,
                artifact_path=path,
                content=content,
                qa_status="PASS",
            )

        self.transition_phase(project_id, prev_phase, phase)
        with self.db._conn:
            self.db.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="workflow_engine",
                    action="PHASE_GATE_DECIDED",
                    payload={
                        "phase": phase,
                        "status": "PASS",
                        "artifact_count": len(artifacts),
                    },
                )
            )
        return {
            "phase": phase,
            "status": "PASS",
            "artifacts": artifacts,
        }
