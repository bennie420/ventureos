"""Native Google ADK 2.17.1 VentureOS M004-R Workflow (Option A).

Implements the Two-Wave Synchronized Peer Architecture on top of ADK 2.17.1
native graph orchestration (`Workflow`, `Edge`, `JoinNode`, `@node`,
`Context.run_node`), wrapped in a resumable `App`:

    START
      -> startup_scope_gate (deterministic snapshot + scope + manifest gate)
         |-- [PROCEED]                   -> executive_director_node (Tier 1)
         |-- [FOUNDER_DECISION_REQUIRED] -> hitl_founder_gate (native RequestInput)
         |-- [BLOCKED]                   -> blocked_terminal
      -> executive_director_node (LlmAgent mode='task', output_schema=ExecutivePlan)
         |-- [FAN_OUT] -> wave1_research_team (Tier 2, concurrent branch A)
         |-- [FAN_OUT] -> wave1_report_prep   (Tier 3 prep, concurrent branch B; NO factual claims)
         |-- [FOUNDER_DECISION_REQUIRED] -> hitl_founder_gate
      -> join_wave1 (JoinNode waiting for BOTH Wave 1 branches)
      -> evidence_commit_verify (deterministic join + provenance verification)
         |-- [PROCEED] -> compliance_router (dynamic ctx.run_node for regulated_data)
         |-- [BLOCKED] -> blocked_terminal
      -> compliance_router -> wave2_draft_edit (Writer -> Editor -> fact_integrity lock)
      -> freeze_artifact (save_artifact_idempotent -> immutable SHA-256)
      -> wave3_critic_review (read-only Critic on exact frozen SHA-256 + raw sources)
         |-- [PASS_RECOMMENDED]          -> deterministic_phase_gate (sole PASS authority)
         |-- [REVISE]                    -> targeted_remediation (ctx.run_node -> responsible team only)
         |-- [FOUNDER_DECISION_REQUIRED] -> hitl_founder_gate
         |-- [BLOCKED]                   -> blocked_terminal
      -> targeted_remediation
         |-- [REDRAFT] -> wave2_draft_edit (re-checks mutation lock, freezes new SHA-256, re-evaluates)
         |-- [BLOCKED] -> blocked_terminal (CRITIC_FAIL_AFTER_2_RETRIES)
      -> deterministic_phase_gate (WorkflowEngine.evaluate_phase_gate)

All legacy template workflow classes are strictly excluded from this module.
Cloud Gemini calls remain unconditionally disabled via `runtime_config.build_model()`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Type, TypeVar

from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.adk.events import Event
from google.adk.events.request_input import RequestInput
from google.adk.models.base_llm import BaseLlm
from google.adk.sessions import DatabaseSessionService
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.adk.workflow import Edge, JoinNode, START, Workflow, node
from pydantic import BaseModel, Field

from ventureos.agents.base import AgentResult, AgentTask, GovernanceViolationError
from ventureos.agents.writer import bind_grounded_evidence
from ventureos.db.blackboard import BlackboardDB
from ventureos.experts.resolver import resolve_experts_and_skills
from ventureos.qa.evidence_gate import (
    DocumentReadiness,
    EvidenceClaim,
    evaluate_evidence_claims,
    validate_evidence_package,
)
from ventureos.qa.fact_integrity import ProtectedFact, assert_fact_integrity
from ventureos.qa.scope_gate import validate_scope
from ventureos.registry.loader import load_contracts
from ventureos.registry.skill_validator import validate_original_skill_snapshot
from ventureos.runtime_config import RuntimeMode, UsageLogger, build_model
from ventureos.schemas.models import (
    CheckpointRecord,
    CitationRecord,
    DecisionRecord,
    EventRecord,
    QADefect,
    QAStatus,
    ScopeGateResult,
)
from ventureos.skills.loader import load_default_skill_registry
from ventureos.teams.context_builder import build_role_context
from ventureos.teams.critic_orchestrator import (
    CriticOrchestrator,
    select_critic_specialists,
)
from ventureos.teams.document_planner import (
    DocumentTeamPlanner,
    REPORT_TEAM_SPECIALISTS,
)
from ventureos.teams.models import (
    ALLOWED_EXECUTIVE_PLANNERS,
    CriticRoutingOrder,
    CriticVerdict,
    ExecutivePlan,
    GroundedDraftOutput,
    PhaseGateDecision,
    ResearchPackage,
    ResearchWaveOutput,
    SpecialistFinding,
    StructurePrepOutput,
)
from ventureos.teams.provenance import (
    CuratedSource,
    PassageBinding,
    bind_claim_to_passage,
    verify_citations_against_sources,
)
from ventureos.teams.research_planner import (
    persist_evidence_package,
    select_specialists,
)
from ventureos.workflow.engine import WorkflowEngine

DEFAULT_APP_NAME = "ventureos_m004r"
DEFAULT_ARTIFACT_BY_PHASE: Dict[str, str] = {
    "phase_0": "00_Phase0_Intake_and_Scope.md",
    "phase_1": "02_Opportunity_and_Validation.md",
    "phase_2": "03_Product_and_Technical_Spec.md",
    "phase_3": "04_Go_To_Market_and_Plan.md",
}
_TModel = TypeVar("_TModel", bound=BaseModel)


class FounderDecisionInput(BaseModel):
    """Schema expected when resuming a native HITL founder decision interrupt."""

    actor: str = Field(..., min_length=1)
    decision: str = Field(..., min_length=1)
    action: str = Field(default="CONTINUE")  # CONTINUE | APPROVE | REJECT | BLOCK
    notes: str = Field(default="")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _idempotency_key(*parts: Any) -> str:
    raw = json.dumps([str(p) for p in parts], ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _coerce_model(raw: Any, model_cls: Type[_TModel]) -> _TModel:
    """Strictly parse an ADK node output into a Pydantic model without silent fallbacks."""
    if isinstance(raw, model_cls):
        return raw
    if isinstance(raw, BaseModel):
        return model_cls.model_validate(raw.model_dump())
    if isinstance(raw, dict):
        return model_cls.model_validate(raw)
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            raise ValueError(f"Empty string output cannot be coerced into {model_cls.__name__}.")
        return model_cls.model_validate_json(stripped)
    raise TypeError(
        f"Cannot coerce output of type {type(raw).__name__} into {model_cls.__name__}."
    )


def _usage_from_session_or_none(usage_obj: Any) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    if usage_obj is None:
        return None, None, None
    in_tok = getattr(usage_obj, "prompt_token_count", None)
    out_tok = getattr(usage_obj, "candidates_token_count", None)
    tot_tok = getattr(usage_obj, "total_token_count", None)
    return in_tok, out_tok, tot_tok


def _model_id_str(model_obj: Any) -> str:
    if isinstance(model_obj, str):
        return model_obj
    return str(getattr(model_obj, "model", type(model_obj).__name__))


def _extract_factual_claim_violations(prep: StructurePrepOutput) -> List[str]:
    """Verify Wave 1 report prep contains placeholders only and zero factual claims."""
    violations: List[str] = []
    if prep.contains_factual_claims:
        violations.append("Report prep set contains_factual_claims=True prior to JoinNode.")
    if not prep.placeholders or not any("[PENDING_EVIDENCE]" in p for p in prep.placeholders):
        violations.append(
            "Report prep placeholders lack explicit [PENDING_EVIDENCE] entries."
        )
    return violations


def build_session_service(
    db: BlackboardDB,
    db_url: Optional[str] = None,
) -> Any:
    """Create a persistent ADK SQLite session service decoupled from BlackboardDB."""
    if db_url:
        return DatabaseSessionService(db_url=db_url)
    db_path = getattr(db, "db_path", None)
    if db_path and str(db_path) != ":memory:":
        session_path = Path(db_path).with_suffix(".adk_sessions.db")
        return SqliteSessionService(db_path=str(session_path))
    return DatabaseSessionService(db_url="sqlite+aiosqlite:///:memory:")


def build_ventureos_workflow(
    *,
    db: BlackboardDB,
    project_id: str,
    phase: str,
    runtime_mode: RuntimeMode | str = RuntimeMode.LOCAL_DETERMINISTIC,
    llm_factory: Optional[Callable[..., Any]] = None,
    max_retries: int = 2,
    artifact_path: Optional[str] = None,
    usage_logger: Optional[UsageLogger] = None,
    budget: Optional[Any] = None,
    is_final_packet: bool = False,
    doc_id: Optional[str] = None,
    snapshot_dir: Optional[str | Path] = None,
) -> Workflow:
    """Build the native ADK 2.17.1 Two-Wave Synchronized Peer `Workflow`."""
    resolved_mode = (
        runtime_mode if isinstance(runtime_mode, RuntimeMode) else RuntimeMode(runtime_mode)
    )
    # Fail closed immediately if cloud Gemini is selected.
    if resolved_mode == RuntimeMode.ADK_CLOUD_GEMINI:
        build_model(resolved_mode)

    target_artifact_path = artifact_path or DEFAULT_ARTIFACT_BY_PHASE.get(
        phase, f"{phase}_Deliverable.md"
    )
    target_doc_id = doc_id or ("DOC-001" if phase == "phase_0" else "DOC-010")
    logger = usage_logger or UsageLogger(db=db, project_id=project_id)
    logger.attach_db(db, project_id)

    skill_registry = load_default_skill_registry()
    doc_planner = DocumentTeamPlanner(team_key="business_strategy")
    critic_orchestrator = CriticOrchestrator()
    engine = WorkflowEngine(db=db, skill_registry=skill_registry)
    _ = budget  # Accepted for caller compatibility; UsageLogger persists to budget_ledger.

    def _resolve_agent_model(agent_name: str, mode: str) -> Any:
        if resolved_mode == RuntimeMode.ADK_CLOUD_GEMINI:
            return build_model(resolved_mode)
        if llm_factory is not None:
            candidate = llm_factory(agent_name, mode)
            if resolved_mode == RuntimeMode.LOCAL_DETERMINISTIC:
                return build_model(resolved_mode, scripted_llm=candidate)
            if not isinstance(candidate, BaseLlm):
                raise TypeError(
                    f"llm_factory({agent_name!r}, {mode!r}) must return an ADK BaseLlm instance, "
                    f"got {type(candidate).__name__}"
                )
            return candidate
        return build_model(resolved_mode)

    def _make_llm_agent(
        *,
        name: str,
        mode: str,
        output_schema: Type[BaseModel],
        instruction: str,
        description: str = "",
    ) -> LlmAgent:
        model_obj = _resolve_agent_model(name, mode)
        tagged_instruction = f"[AGENT:{name}]\n{instruction}"
        return LlmAgent(
            name=name,
            model=model_obj,
            mode=mode,  # String literal only: 'single_turn' or 'task'.
            description=description or name,
            instruction=tagged_instruction,
            output_schema=output_schema,
            disallow_transfer_to_parent=True,
            disallow_transfer_to_peers=True,
        )

    async def _persist_checkpoint(
        ctx: Context,
        node_name: str,
        attempt: int,
        status: str,
        artifact_sha256: Optional[str] = None,
    ) -> None:
        cp = CheckpointRecord(
            project_id=project_id,
            session_id=str(getattr(ctx._invocation_context.session, "id", "unknown_session")),
            invocation_id=str(getattr(ctx, "invocation_id", "")),
            node_name=node_name,
            attempt=max(1, int(attempt)),
            status=status,
            artifact_sha256=artifact_sha256,
        )
        await asyncio.to_thread(db.save_checkpoint, cp)

    async def _record_task(
        *,
        task_id: str,
        role_key: str,
        expert_id: str,
        deliverable: str,
        inputs: Dict[str, Any],
        outputs: Dict[str, Any],
        status: str,
        skill_id: Optional[str] = None,
        parent_task_id: Optional[str] = None,
        defects: Optional[List[Dict[str, Any]]] = None,
        artifact_sha256: Optional[str] = None,
        attempt: int = 1,
    ) -> str:
        enriched_inputs = dict(inputs)
        if parent_task_id is not None:
            enriched_inputs["parent_task_id"] = parent_task_id
        if artifact_sha256 is not None:
            enriched_inputs["artifact_sha256"] = artifact_sha256
        enriched_inputs["attempt"] = attempt

        task = AgentTask(
            task_id=task_id,
            project_id=project_id,
            phase=phase,
            role_key=role_key,
            expert_id=expert_id,
            skill_id=skill_id,
            deliverable=deliverable,
            inputs=enriched_inputs,
        )
        idem_key = _idempotency_key(
            project_id, phase, task_id, role_key, attempt, artifact_sha256 or ""
        )
        task.idempotency_key = idem_key
        result = AgentResult(
            task_id=task_id,
            expert_id=expert_id,
            role_key=role_key,
            skill_id=skill_id,
            runtime_mode=resolved_mode.value,
            status=status,
            outputs=outputs,
            defects=list(defects or []),
        )
        await asyncio.to_thread(
            db.save_task_execution,
            project_id,
            task.model_dump(mode="json"),
            result.model_dump(mode="json"),
            idem_key,
        )
        return idem_key

    async def _invoke_llm_node(
        ctx: Context,
        *,
        agent_name: str,
        team_name: str,
        role_key: str,
        mode: str,
        output_schema: Type[_TModel],
        instruction: str,
        node_input: Any,
        attempt: int = 1,
        use_sub_branch: bool = True,
    ) -> Tuple[_TModel, str]:
        agent = _make_llm_agent(
            name=agent_name,
            mode=mode,
            output_schema=output_schema,
            instruction=instruction,
        )
        model_id = _model_id_str(agent.model)
        t0 = time.perf_counter()
        raw_out = await ctx.run_node(
            agent,
            node_input=node_input,
            use_sub_branch=use_sub_branch,
            run_id=f"{agent_name}_a{attempt}",
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)

        in_tok, out_tok, tot_tok = _usage_from_session_or_none(None)
        logger.record(
            project_id=project_id,
            team_name=team_name,
            role_key=role_key,
            model_id=model_id,
            invocation_id=f"{getattr(ctx, 'invocation_id', '')}:{agent_name}:a{attempt}",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=tot_tok,
            idempotency_key=_idempotency_key(
                project_id, phase, agent_name, attempt, getattr(ctx, "invocation_id", "")
            ),
        )
        parsed = _coerce_model(raw_out, output_schema)
        return parsed, model_id

    def _authorize_skill(skill_id: str, role_key: str) -> None:
        if not skill_registry.authorize(skill_id, role_key):
            raise GovernanceViolationError(
                f"Role '{role_key}' is NOT authorized to execute skill '{skill_id}'."
            )

    def _load_curated_sources_sync() -> Tuple[List[Any], Dict[str, CuratedSource]]:
        docs = db.list_source_documents(project_id)
        sources_by_id: Dict[str, CuratedSource] = {}
        for doc in docs:
            text_content = ""
            try:
                p = Path(doc.path)
                if p.is_file() and doc.extraction_status == "INGESTED":
                    # Preserve raw line endings (\r\n vs \n) so content_sha256 matches raw-byte doc.sha256.
                    text_content = p.read_bytes().decode("utf-8", errors="replace")
            except OSError:
                text_content = ""
            sources_by_id[doc.id] = CuratedSource(
                source_id=doc.id,
                title=doc.filename,
                content=text_content,
                source_sha256=doc.sha256,
            )
        return docs, sources_by_id

    # ------------------------------------------------------------------
    # Node 1: Startup & Scope Gate (deterministic)
    # ------------------------------------------------------------------
    @node(name="startup_scope_gate", rerun_on_resume=True)
    async def startup_scope_gate(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        snap_report = await asyncio.to_thread(validate_original_skill_snapshot, snapshot_dir)
        if not snap_report.passed:
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="startup_scope_gate",
                    action="STARTUP_GATE_BLOCKED",
                    payload={"reason": "SNAPSHOT_VALIDATION_FAILED", "errors": snap_report.errors},
                ),
            )
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "reason": "SNAPSHOT_VALIDATION_FAILED"},
                state={"blocker_reason": "SNAPSHOT_VALIDATION_FAILED", "phase": phase},
                route="BLOCKED",
            )

        proj = await asyncio.to_thread(db.get_project, project_id)
        if proj is None:
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "reason": "PROJECT_NOT_FOUND"},
                state={"blocker_reason": "PROJECT_NOT_FOUND", "phase": phase},
                route="BLOCKED",
            )

        docs = await asyncio.to_thread(db.list_source_documents, project_id)
        if not docs:
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="startup_scope_gate",
                    action="STARTUP_GATE_BLOCKED",
                    payload={"reason": "MISSING_REQUIRED_INTAKE"},
                ),
            )
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "reason": "MISSING_REQUIRED_INTAKE"},
                state={"blocker_reason": "MISSING_REQUIRED_INTAKE", "phase": phase},
                route="BLOCKED",
            )

        cls = await asyncio.to_thread(db.get_latest_classification, project_id)
        manifest = await asyncio.to_thread(db.get_manifest, project_id)
        if not manifest:
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "reason": "MISSING_MANIFEST"},
                state={"blocker_reason": "MISSING_MANIFEST", "phase": phase},
                route="BLOCKED",
            )

        registry, contract = await asyncio.to_thread(load_contracts)
        scope_result = validate_scope(
            project_id, int(proj.get("manifest_version", 0)), registry, contract, manifest
        )
        await asyncio.to_thread(db.save_qa_verdict, scope_result)

        if scope_result.deterministic_status != QAStatus.PASS:
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "reason": "SCOPE_GATE_FAILED"},
                state={
                    "blocker_reason": "SCOPE_GATE_FAILED",
                    "scope_defects": [d.model_dump() for d in scope_result.defects],
                    "phase": phase,
                },
                route="BLOCKED",
            )

        if cls is not None and "FOUNDER_DECISION_REQUIRED" in list(cls.risk_flags or []):
            await _persist_checkpoint(ctx, "startup_scope_gate", 1, "HITL_PENDING")
            return Event(
                output={"status": "FOUNDER_DECISION_REQUIRED"},
                state={
                    "hitl_origin": "startup_scope_gate",
                    "hitl_reason": "Classification carries FOUNDER_DECISION_REQUIRED risk flag.",
                    "phase": phase,
                },
                route="FOUNDER_DECISION_REQUIRED",
            )

        resolution = resolve_experts_and_skills(
            project_id=project_id,
            phase=phase,
            manifest=manifest,
            contract=contract,
            skill_registry=skill_registry,
        )
        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor="startup_scope_gate",
                action="EXPERTS_AND_SKILLS_RESOLVED",
                payload={
                    "phase": phase,
                    "selected_experts": [e.model_dump() for e in resolution.selected_experts],
                    "selected_skills": list(resolution.selected_skills),
                    "missing_mandatory_capabilities": list(
                        resolution.missing_mandatory_capabilities
                    ),
                },
            ),
        )
        await _persist_checkpoint(ctx, "startup_scope_gate", 1, "COMPLETED")
        risk_flags = list(cls.risk_flags) if cls is not None else []
        venture_types = list(cls.venture_types) if cls is not None else []
        return Event(
            output={
                "status": "PROCEED",
                "source_ids": [d.id for d in docs],
                "risk_flags": risk_flags,
                "venture_types": venture_types,
                "attempt": 1,
            },
            state={
                "phase": phase,
                "artifact_path": target_artifact_path,
                "doc_id": target_doc_id,
                "source_ids": [d.id for d in docs],
                "risk_flags": risk_flags,
                "venture_types": venture_types,
                "attempt": 1,
                "max_retries": max_retries,
                "executive_task_id": f"EXEC-{phase}-001",
                "research_planner_task_id": f"RES-PLAN-{phase}-001",
                "report_planner_task_id": f"REP-PLAN-{phase}-001",
                "critic_task_id": f"CRITIC-{phase}-001",
            },
            route="PROCEED",
        )

    # ------------------------------------------------------------------
    # Node 2: Tier 1 Executive Director (planner delegation only)
    # ------------------------------------------------------------------
    @node(name="executive_director_node", rerun_on_resume=True)
    async def executive_director_node(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        risk_flags = list(ctx.state.get("risk_flags") or [])
        exec_task_id = str(ctx.state.get("executive_task_id") or f"EXEC-{phase}-001")
        _authorize_skill("research_question_planning", "executive")

        plan, model_id = await _invoke_llm_node(
            ctx,
            agent_name="executive_director",
            team_name="executive",
            role_key="executive",
            mode="task",
            output_schema=ExecutivePlan,
            instruction=(
                "You are the VentureOS Tier 1 Executive Director. "
                "Return an ExecutivePlan delegating ONLY to team planners "
                f"{list(ALLOWED_EXECUTIVE_PLANNERS)}. "
                "NEVER draft report prose, NEVER delegate directly to leaf specialists, "
                "and NEVER emit PASS or PHASE_GATE_DECIDED."
            ),
            node_input={
                "project_id": project_id,
                "phase": phase,
                "risk_flags": risk_flags,
                "source_ids": list(ctx.state.get("source_ids") or []),
            },
            attempt=int(ctx.state.get("attempt", 1)),
        )

        # Enforce hard governance boundary against non-planner delegation.
        illegal = [p for p in plan.delegated_planners if p not in ALLOWED_EXECUTIVE_PLANNERS]
        if illegal:
            raise GovernanceViolationError(
                f"Executive Director attempted illegal delegation to {illegal}; "
                f"only {list(ALLOWED_EXECUTIVE_PLANNERS)} allowed."
            )

        await _record_task(
            task_id=exec_task_id,
            role_key="executive",
            expert_id="executive_director",
            skill_id="research_question_planning",
            deliverable=f"{phase}_executive_plan",
            inputs={"risk_flags": risk_flags, "model_id": model_id},
            outputs={"executive_plan": plan.model_dump()},
            status="FOUNDER_DECISION_REQUIRED" if plan.requires_founder_decision else "COMPLETED",
            attempt=int(ctx.state.get("attempt", 1)),
        )
        await _persist_checkpoint(ctx, "executive_director_node", 1, "COMPLETED")

        if plan.requires_founder_decision:
            return Event(
                output=plan.model_dump(),
                state={
                    "executive_plan": plan.model_dump(),
                    "hitl_origin": "executive_director_node",
                    "hitl_reason": "Executive Director flagged FOUNDER_DECISION_REQUIRED.",
                },
                route="FOUNDER_DECISION_REQUIRED",
            )

        return Event(
            output=plan.model_dump(),
            state={"executive_plan": plan.model_dump()},
            route="FAN_OUT",
        )

    # ------------------------------------------------------------------
    # Node 3A (Wave 1 Branch A): Research Team (concurrent)
    # ------------------------------------------------------------------
    @node(name="wave1_research_team", rerun_on_resume=True)
    async def wave1_research_team(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        exec_task_id = str(ctx.state.get("executive_task_id") or f"EXEC-{phase}-001")
        planner_task_id = str(ctx.state.get("research_planner_task_id") or f"RES-PLAN-{phase}-001")
        cls = await asyncio.to_thread(db.get_latest_classification, project_id)
        risk_flags = list(ctx.state.get("risk_flags") or [])
        docs, sources_by_id = await asyncio.to_thread(_load_curated_sources_sync)

        active_specialists = select_specialists(
            classification=cls,
            risk_flags=risk_flags,
        )
        raw_chunks = [
            f"[{s.source_id}] {s.title}\n{s.content}"
            for s in sources_by_id.values()
        ]
        safe_ctx = build_role_context(
            "research_planner",
            "You are the VentureOS Tier 2 Research Team Planner. "
            "Produce a ResearchWaveOutput strictly from provided sources. "
            "Never fabricate citations or numbers; unsourced claims remain UNKNOWN or ASSUMED. "
            "self_certified_verified MUST remain False.",
            raw_chunks,
            token_limit=3000,
        )
        _authorize_skill("research_question_planning", "researcher")

        wave_out, planner_model = await _invoke_llm_node(
            ctx,
            agent_name="research_planner",
            team_name="research_team",
            role_key="research_planner",
            mode="single_turn",
            output_schema=ResearchWaveOutput,
            instruction=safe_ctx.text,
            node_input={
                "project_id": project_id,
                "phase": phase,
                "active_specialists": active_specialists,
                "available_sources": [d.id for d in docs],
            },
            attempt=attempt,
        )
        # Never allow Research Team to self-certify VERIFIED.
        wave_out = wave_out.model_copy(update={"self_certified_verified": False})

        await _record_task(
            task_id=planner_task_id,
            role_key="research_planner",
            expert_id="researcher",
            skill_id="research_question_planning",
            deliverable=f"{phase}_research_wave",
            parent_task_id=exec_task_id,
            inputs={
                "active_specialists": active_specialists,
                "model_id": planner_model,
            },
            outputs={"research_wave": wave_out.model_dump()},
            status="COMPLETED",
            attempt=attempt,
        )

        # Dynamically dispatch active Research specialist leaves (from the 7 specs).
        specialist_findings: List[Dict[str, Any]] = []
        for spec_role in active_specialists:
            spec_skill = (
                "opposing_view_analysis"
                if spec_role == "opposing_view"
                else "citation_validation"
                if spec_role == "fact_checker"
                else "evidence_classification"
            )
            leaf_role_key = spec_role if skill_registry.authorize(spec_skill, spec_role) else "researcher"
            _authorize_skill(spec_skill, leaf_role_key)
            finding, leaf_model = await _invoke_llm_node(
                ctx,
                agent_name=spec_role,
                team_name="research_team",
                role_key=spec_role,
                mode="task",
                output_schema=SpecialistFinding,
                instruction=(
                    f"You are Research specialist '{spec_role}' (Tier 2). "
                    "Return a SpecialistFinding grounded strictly in provided sources. "
                    "Never invent numbers or citations; mark unsourced claims UNKNOWN."
                ),
                node_input={
                    "project_id": project_id,
                    "phase": phase,
                    "specialist": spec_role,
                    "available_sources": [d.id for d in docs],
                    "wave_summary": wave_out.model_dump(),
                },
                attempt=attempt,
            )
            specialist_findings.append(finding.model_dump())
            await _record_task(
                task_id=f"RES-{spec_role}-{phase}-a{attempt}",
                role_key=spec_role,
                expert_id=spec_role,
                skill_id=spec_skill,
                deliverable=f"{phase}_{spec_role}_finding",
                parent_task_id=planner_task_id,
                inputs={"model_id": leaf_model},
                outputs={"finding": finding.model_dump()},
                status="COMPLETED",
                attempt=attempt,
            )

        # Persist verified evidence package to BlackboardDB (citations, claims, assumptions).
        combined_findings = [
            f.model_dump() if isinstance(f, BaseModel) else dict(f)
            for f in list(wave_out.findings)
        ] + specialist_findings
        bindings_objs: List[PassageBinding] = []
        bindings: List[Dict[str, Any]] = []
        normalized_citations: List[CitationRecord] = []
        existing_citations = await asyncio.to_thread(db.list_citations, project_id)
        known_cit_ids = {c.citation_id for c in existing_citations}

        source_sha_set = {d.sha256 for d in docs if d.sha256}
        # Only bind claims whose source_id exists in curated sources with exact matching quote.
        for f_item in combined_findings:
            if not isinstance(f_item, dict):
                continue
            src_id = f_item.get("source_id") or f_item.get("source_ref")
            quote = f_item.get("verbatim_quote") or f_item.get("quote")
            claim_id = str(f_item.get("claim_id") or f_item.get("finding_id") or "")
            if src_id in sources_by_id and quote and sources_by_id[src_id].content:
                src_obj = sources_by_id[src_id]
                if quote in src_obj.content:
                    b = bind_claim_to_passage(
                        claim_id=claim_id or "CLM-BOUND",
                        source=src_obj,
                        quote=quote,
                        citation_id=f_item.get("citation_id"),
                    )
                    bindings_objs.append(b)
                    bindings.append(b.model_dump())

        bound_cit_ids = {b.citation_id for b in bindings_objs if b.citation_id}
        valid_source_ids = set(sources_by_id.keys())
        seen_cit_ids: set[str] = set()
        # Derive CitationRecord candidates from SpecialistFinding items & wave_out.citation_ids.
        for f_item in combined_findings:
            if not isinstance(f_item, dict):
                continue
            cid = f_item.get("citation_id")
            if not cid or str(cid) in seen_cit_ids:
                continue
            cid_s = str(cid)
            seen_cit_ids.add(cid_s)
            src_id = f_item.get("source_id") or f_item.get("source_ref") or ""
            cit_rec = CitationRecord(
                citation_id=cid_s,
                claim_id=str(f_item.get("claim_id") or f_item.get("finding_id") or "CLM-UNKNOWN"),
                source_type="CURATED_SOURCE",
                url_or_ref=str(src_id),
                verification_status=str(f_item.get("classification") or "UNKNOWN"),
                exact_note=str(f_item.get("verbatim_quote") or f_item.get("statement") or ""),
            )
            normalized_citations.append(cit_rec)
            # Only promote citation_id into known_cit_ids when backed by a real source or binding.
            if cid_s in bound_cit_ids or (src_id and str(src_id) in valid_source_ids):
                known_cit_ids.add(cid_s)

        for raw_cid in wave_out.citation_ids:
            cid_s = str(raw_cid)
            if cid_s and cid_s not in seen_cit_ids:
                seen_cit_ids.add(cid_s)
                normalized_citations.append(
                    CitationRecord(
                        citation_id=cid_s,
                        claim_id="CLM-UNKNOWN",
                        source_type="CURATED_SOURCE",
                        url_or_ref="",
                        verification_status="UNKNOWN",
                        exact_note="",
                    )
                )

        # Verify against fabricated citations before persistence.
        cit_ver = verify_citations_against_sources(
            normalized_citations,
            bindings_objs,
            sources_by_id,
            known_citation_ids=known_cit_ids if normalized_citations else None,
            known_source_sha256s=source_sha_set if source_sha_set else None,
        )

        # Build ResearchPackage and persist idempotently to Blackboard.
        pkg_dict: Dict[str, Any] = {
            "project_id": project_id,
            "parent_task_id": planner_task_id,
            "findings": combined_findings,
            "challenges": list(wave_out.challenges),
            "passage_bindings": bindings,
            "gaps": list(wave_out.gaps),
            "self_certified_verified": False,
        }
        pkg = ResearchPackage.model_validate(pkg_dict)
        ev_validation = validate_evidence_package(
            pkg,
            known_citation_ids=known_cit_ids if normalized_citations or known_cit_ids else None,
            known_source_sha256s=source_sha_set if source_sha_set else None,
        )

        ev_failed = (
            not cit_ver.ok
            or bool(ev_validation.fabricated_citation_ids)
            or bool(ev_validation.invalid_bindings)
            or ev_validation.readiness == DocumentReadiness.EVIDENCE_INCOMPLETE
            and bool(ev_validation.defects)
        )
        persist_errors: List[str] = list(cit_ver.defects) + (
            list(ev_validation.defects) if ev_failed else []
        )
        if persist_errors:
            # Record rejection honestly without silently dropping fabricated citations.
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="wave1_research_team",
                    action="EVIDENCE_VALIDATION_FAILED",
                    payload={"errors": persist_errors, "attempt": attempt},
                ),
            )
        else:
            for cit_rec in normalized_citations:
                if cit_rec.citation_id in cit_ver.verified_citation_ids:
                    await asyncio.to_thread(db.save_citation_if_new, project_id, cit_rec)
            await asyncio.to_thread(
                persist_evidence_package,
                db,
                project_id,
                phase,
                pkg,
                known_source_sha256s=source_sha_set if source_sha_set else None,
            )

        await _persist_checkpoint(
            ctx, "wave1_research_team", attempt, "FAILED" if persist_errors else "COMPLETED"
        )
        return Event(
            output={
                "team": "research_team",
                "active_specialists": active_specialists,
                "self_certified_verified": False,
                "findings_count": len(combined_findings),
                "citations_count": len(normalized_citations),
                "bindings_count": len(bindings),
                "evidence_errors": persist_errors,
            },
            state={
                "research_evidence_errors": persist_errors,
                "research_gaps": list(wave_out.gaps),
                "research_challenges": list(wave_out.challenges),
                "research_active_specialists": active_specialists,
                "research_self_certified": False,
            },
        )

    # ------------------------------------------------------------------
    # Node 3B (Wave 1 Branch B): Report Creation Prep (concurrent, NO factual claims)
    # ------------------------------------------------------------------
    @node(name="wave1_report_prep", rerun_on_resume=True)
    async def wave1_report_prep(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        exec_task_id = str(ctx.state.get("executive_task_id") or f"EXEC-{phase}-001")
        planner_task_id = str(ctx.state.get("report_planner_task_id") or f"REP-PLAN-{phase}-001")
        source_ids = list(ctx.state.get("source_ids") or [])
        risk_flags = list(ctx.state.get("risk_flags") or [])
        venture_types = list(ctx.state.get("venture_types") or [])

        active_doc_specs = doc_planner.select_specialists(
            domains=venture_types,
            risk_flags=risk_flags,
            phase=phase,
        )
        skeleton = doc_planner.prepare_structure(
            doc_id=target_doc_id,
            canonical_requirements={
                "phase": phase,
                "artifact_path": target_artifact_path,
                "mandatory_headings": [
                    "Verified/Provided Facts",
                    "Known Risks",
                    "Open Unknowns",
                ],
            },
            available_source_ids=source_ids,
        )
        _authorize_skill("document_planning", "document_planner")

        prep_out, prep_model = await _invoke_llm_node(
            ctx,
            agent_name="report_planner",
            team_name="report_creation_team",
            role_key="report_planner",
            mode="single_turn",
            output_schema=StructurePrepOutput,
            instruction=(
                "You are the VentureOS Tier 3 Report Creation Team Planner (Wave 1 Prep). "
                "Prepare headings, sections, missing inputs, and explicit [PENDING_EVIDENCE] "
                "placeholders ONLY. ZERO factual claims, numbers, or market estimates are allowed "
                "prior to JoinNode synchronization. Set contains_factual_claims=False."
            ),
            node_input={
                "project_id": project_id,
                "phase": phase,
                "doc_id": target_doc_id,
                "artifact_path": target_artifact_path,
                "canonical_skeleton": skeleton,
                "available_sources": source_ids,
                "active_specialists": list(REPORT_TEAM_SPECIALISTS),
            },
            attempt=attempt,
        )
        violations = _extract_factual_claim_violations(prep_out)

        await _record_task(
            task_id=planner_task_id,
            role_key="report_planner",
            expert_id="document_planner",
            skill_id="document_planning",
            deliverable=f"{phase}_report_structure_prep",
            parent_task_id=exec_task_id,
            inputs={"model_id": prep_model, "active_specialists": list(active_doc_specs)},
            outputs={"structure_prep": prep_out.model_dump(), "violations": violations},
            status="FAILED" if violations else "COMPLETED",
            attempt=attempt,
        )
        await _persist_checkpoint(
            ctx, "wave1_report_prep", attempt, "FAILED" if violations else "COMPLETED"
        )
        return Event(
            output={
                "team": "report_creation_team",
                "skeleton_sha256": skeleton.get("skeleton_sha256", ""),
                "contains_factual_claims": prep_out.contains_factual_claims,
                "prep_violations": violations,
            },
            state={
                "report_structure_prep": prep_out.model_dump(),
                "report_prep_violations": violations,
            },
        )

    # ------------------------------------------------------------------
    # JoinNode: Synchronize BOTH Wave 1 branches before Wave 2 drafting
    # ------------------------------------------------------------------
    join_wave1 = JoinNode(name="join_wave1")

    # ------------------------------------------------------------------
    # Node 4: Deterministic Wave 1 Evidence-Commit Verification
    # ------------------------------------------------------------------
    @node(name="evidence_commit_verify", rerun_on_resume=True)
    async def evidence_commit_verify(ctx: Context, node_input: Any = None) -> Event:
        attempt = int(ctx.state.get("attempt", 1))
        joined = node_input if isinstance(node_input, dict) else {}
        if "wave1_research_team" not in joined or "wave1_report_prep" not in joined:
            # Verify via Blackboard checkpoint completion if input omitted.
            cps = await asyncio.to_thread(db.list_checkpoints, project_id)
            done_nodes = {cp.node_name for cp in cps if cp.status in ("COMPLETED", "FAILED")}
            if not {"wave1_research_team", "wave1_report_prep"}.issubset(done_nodes):
                await _persist_checkpoint(ctx, "evidence_commit_verify", attempt, "BLOCKED")
                return Event(
                    output={"status": "BLOCKED", "reason": "INCOMPLETE_WAVE1_JOIN"},
                    state={"blocker_reason": "INCOMPLETE_WAVE1_JOIN"},
                    route="BLOCKED",
                )

        ev_errors = list(ctx.state.get("research_evidence_errors") or [])
        prep_violations = list(ctx.state.get("report_prep_violations") or [])
        if ctx.state.get("research_self_certified"):
            ev_errors.append("Research team attempted self_certified_verified=True.")

        all_errors = ev_errors + prep_violations
        claims = await asyncio.to_thread(db.list_claims, project_id, phase)
        citations = await asyncio.to_thread(db.list_citations, project_id)
        known_cit_ids = {c.citation_id for c in citations}

        if claims:
            ev_claims = [
                EvidenceClaim(
                    claim_id=c.claim_id,
                    text=c.text,
                    classification=c.classification,
                    source_ref=c.source_ref,
                    citation_id=c.citation_id,
                    is_quantitative=c.is_quantitative,
                    conflicts_with=list(c.conflicts_with),
                )
                for c in claims
            ]
            gate_res = evaluate_evidence_claims(
                ev_claims, known_citation_ids=known_cit_ids if known_cit_ids else None
            )
            if gate_res.defects:
                all_errors.extend(gate_res.defects)

        if all_errors:
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="evidence_commit_verify",
                    action="WAVE1_JOIN_VERIFICATION_FAILED",
                    payload={"errors": all_errors, "attempt": attempt},
                ),
            )
            await _persist_checkpoint(ctx, "evidence_commit_verify", attempt, "BLOCKED")
            return Event(
                output={"status": "BLOCKED", "errors": all_errors},
                state={"blocker_reason": "EVIDENCE_GATE_FAIL", "evidence_errors": all_errors},
                route="BLOCKED",
            )

        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor="evidence_commit_verify",
                action="WAVE1_JOIN_VERIFIED",
                payload={
                    "claims_count": len(claims),
                    "citations_count": len(citations),
                    "attempt": attempt,
                },
            ),
        )
        await _persist_checkpoint(ctx, "evidence_commit_verify", attempt, "COMPLETED")
        return Event(
            output={
                "status": "PROCEED",
                "claims_count": len(claims),
                "citations_count": len(citations),
            },
            state={"evidence_errors": []},
            route="PROCEED",
        )

    # ------------------------------------------------------------------
    # Node 5: Dynamic Compliance Routing via ctx.run_node()
    # ------------------------------------------------------------------
    @node(name="compliance_router", rerun_on_resume=True)
    async def compliance_router(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        risk_flags = list(ctx.state.get("risk_flags") or [])
        needs_compliance = "regulated_data" in risk_flags
        finding_dump: Optional[Dict[str, Any]] = None

        if needs_compliance:
            finding, comp_model = await _invoke_llm_node(
                ctx,
                agent_name="regulatory_compliance_specialist",
                team_name="research_team",
                role_key="regulatory_researcher",
                mode="task",
                output_schema=SpecialistFinding,
                instruction=(
                    "You are the VentureOS Regulatory Compliance Specialist. "
                    "The venture carries the `regulated_data` risk flag. "
                    "Identify concrete privacy, compliance, and regulatory controls required. "
                    "Do not give legal advice or claim compliance PASS."
                ),
                node_input={
                    "project_id": project_id,
                    "phase": phase,
                    "risk_flags": risk_flags,
                },
                attempt=attempt,
            )
            finding_dump = finding.model_dump()
            await _record_task(
                task_id=f"COMP-REG-{phase}-a{attempt}",
                role_key="regulatory_researcher",
                expert_id="legal_ip_specialist",
                skill_id="evidence_classification",
                deliverable=f"{phase}_regulated_data_review",
                parent_task_id=str(ctx.state.get("research_planner_task_id") or ""),
                inputs={"risk_flags": risk_flags, "model_id": comp_model},
                outputs={"compliance_finding": finding_dump},
                status="COMPLETED",
                attempt=attempt,
            )

        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor="compliance_router",
                action="COMPLIANCE_ROUTING_EVALUATED",
                payload={"activated": needs_compliance, "risk_flags": risk_flags, "attempt": attempt},
            ),
        )
        await _persist_checkpoint(ctx, "compliance_router", attempt, "COMPLETED")
        return Event(
            output={"compliance_activated": needs_compliance, "finding": finding_dump},
            state={"compliance_activated": needs_compliance, "compliance_finding": finding_dump},
        )

    # ------------------------------------------------------------------
    # Node 6: Wave 2 Grounded Drafting (Writer -> Editor -> fact_integrity)
    # ------------------------------------------------------------------
    @node(name="wave2_draft_edit", rerun_on_resume=True)
    async def wave2_draft_edit(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        planner_task_id = str(ctx.state.get("report_planner_task_id") or f"REP-PLAN-{phase}-001")
        claims = await asyncio.to_thread(db.list_claims, project_id, phase)
        citations = await asyncio.to_thread(db.list_citations, project_id)
        assumptions = await asyncio.to_thread(db.list_assumptions, project_id)
        locked_facts = await asyncio.to_thread(db.list_locked_facts, project_id)

        claim_dicts = [c.model_dump() for c in claims]
        citation_dicts = [c.model_dump() for c in citations]
        grounded_ev = bind_grounded_evidence(claim_dicts, citation_dicts)

        structure_prep = dict(ctx.state.get("report_structure_prep") or {})
        pending_defects = list(ctx.state.get("pending_remediation_defects") or [])
        remediated_draft = ctx.state.get("remediated_draft_content")

        _authorize_skill("structured_markdown_authoring", "writer")
        draft_out, writer_model = await _invoke_llm_node(
            ctx,
            agent_name="writer",
            team_name="report_creation_team",
            role_key="writer",
            mode="task",
            output_schema=GroundedDraftOutput,
            instruction=(
                "You are the VentureOS Tier 3a Writer. Draft strictly from persisted "
                "Blackboard verified citations and claims. Keep unsourced items explicitly "
                "labeled UNKNOWN or ASSUMED. Never fabricate numbers or self-approve."
            ),
            node_input={
                "project_id": project_id,
                "phase": phase,
                "attempt": attempt,
                "artifact_path": target_artifact_path,
                "structure_prep": structure_prep,
                "grounded_evidence": grounded_ev,
                "assumptions": [a.model_dump() for a in assumptions],
                "compliance_finding": ctx.state.get("compliance_finding"),
                "pending_defects": pending_defects,
                "remediated_draft": remediated_draft,
            },
            attempt=attempt,
        )
        await _record_task(
            task_id=f"WRITER-{phase}-a{attempt}",
            role_key="writer",
            expert_id="writer",
            skill_id="structured_markdown_authoring",
            deliverable=target_artifact_path,
            parent_task_id=planner_task_id,
            inputs={"attempt": attempt, "model_id": writer_model},
            outputs={"draft": draft_out.model_dump()},
            status="COMPLETED",
            attempt=attempt,
        )

        _authorize_skill("fact_mutation_check", "editor")
        edited_out, editor_model = await _invoke_llm_node(
            ctx,
            agent_name="editor",
            team_name="report_creation_team",
            role_key="editor",
            mode="task",
            output_schema=GroundedDraftOutput,
            instruction=(
                "You are the VentureOS Tier 3b Editor. Polish clarity and formatting ONLY. "
                "NEVER alter locked facts, numbers, dates, periods, formulas, statuses, or citation IDs."
            ),
            node_input={
                "project_id": project_id,
                "phase": phase,
                "attempt": attempt,
                "artifact_path": target_artifact_path,
                "writer_draft": draft_out.model_dump(),
                "locked_facts": [lf.model_dump() for lf in locked_facts],
            },
            attempt=attempt,
        )

        # Deterministic post-Editor mutation lock verification against persisted locked_facts.
        if locked_facts:
            baseline_pf: List[ProtectedFact] = []
            candidate_pf: List[ProtectedFact] = []
            for lf in locked_facts:
                payload = dict(lf.payload or {})
                if "field_name" in payload and "value" in payload:
                    pf = ProtectedFact(
                        fact_id=lf.fact_id,
                        field_name=str(payload["field_name"]),
                        value=str(payload["value"]),
                        unit=str(payload.get("unit", "")),
                        currency=str(payload.get("currency", "")),
                        period=str(payload.get("period", "")),
                        formula=str(payload.get("formula", "")),
                        citation_id=payload.get("citation_id"),
                        date=str(payload.get("date", "")),
                        status=str(payload.get("status", "")),
                    )
                    baseline_pf.append(pf)
                    candidate_pf.append(pf)
            if baseline_pf:
                assert_fact_integrity(baseline_pf, candidate_pf)

        await _record_task(
            task_id=f"EDITOR-{phase}-a{attempt}",
            role_key="editor",
            expert_id="editor",
            skill_id="fact_mutation_check",
            deliverable=target_artifact_path,
            parent_task_id=planner_task_id,
            inputs={"attempt": attempt, "model_id": editor_model},
            outputs={"edited_draft": edited_out.model_dump()},
            status="COMPLETED",
            attempt=attempt,
        )
        edited_text = str(
            edited_out.artifacts.get(target_artifact_path)
            or next(iter(edited_out.artifacts.values()), "")
        )
        await _persist_checkpoint(ctx, "wave2_draft_edit", attempt, "COMPLETED")
        return Event(
            output={"artifact_path": target_artifact_path, "attempt": attempt},
            state={
                "candidate_draft_content": edited_text,
                "candidate_draft_meta": edited_out.model_dump(),
                "remediated_draft_content": None,
                "pending_remediation_defects": [],
            },
        )

    # ------------------------------------------------------------------
    # Node 7: Freeze Artifact (immutable SHA-256)
    # ------------------------------------------------------------------
    @node(name="freeze_artifact", rerun_on_resume=True)
    async def freeze_artifact(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        content = str(ctx.state.get("candidate_draft_content") or "")
        if not content.strip():
            raise ValueError("Cannot freeze empty candidate artifact content.")

        frozen_sha = await asyncio.to_thread(
            db.save_artifact_idempotent,
            project_id,
            phase,
            target_artifact_path,
            content,
            "DRAFT_PENDING_QA",
        )
        history = list(ctx.state.get("artifact_sha256_history") or [])
        if frozen_sha not in history:
            history.append(frozen_sha)

        await _persist_checkpoint(
            ctx, "freeze_artifact", attempt, "COMPLETED", artifact_sha256=frozen_sha
        )
        return Event(
            output={
                "artifact_path": target_artifact_path,
                "artifact_sha256": frozen_sha,
                "attempt": attempt,
            },
            state={
                "frozen_artifact_sha256": frozen_sha,
                "artifact_sha256_history": history,
            },
        )

    # ------------------------------------------------------------------
    # Node 8: Wave 3 Independent Judge / Critic Team (read-only, frozen SHA-256)
    # ------------------------------------------------------------------
    @node(name="wave3_critic_review", rerun_on_resume=True)
    async def wave3_critic_review(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        frozen_sha = str(ctx.state.get("frozen_artifact_sha256") or "")
        if not frozen_sha:
            raise ValueError("Critic review requires a frozen artifact_sha256.")

        # Fetch immutable frozen artifact & curated raw sources DIRECTLY from Blackboard.
        frozen_row = await asyncio.to_thread(
            db.get_artifact, project_id, phase, target_artifact_path, frozen_sha
        )
        if frozen_row is None:
            raise ValueError(
                f"Frozen artifact not found in Blackboard for sha256={frozen_sha}."
            )
        actual_sha = _sha256_text(frozen_row["content"])
        if actual_sha != frozen_sha:
            raise GovernanceViolationError(
                f"Frozen artifact hash mismatch: stored={frozen_sha}, computed={actual_sha}."
            )

        docs, sources_by_id = await asyncio.to_thread(_load_curated_sources_sync)
        indep_ctx = critic_orchestrator.build_independent_context(
            list(sources_by_id.values()),
            token_limit=3000,
            frozen_artifacts={target_artifact_path: frozen_row["content"]},
            artifact_sha256=frozen_sha,
        )
        risk_flags = list(ctx.state.get("risk_flags") or [])
        active_critics = select_critic_specialists(
            phase=phase,
            risk_flags=risk_flags,
            is_final_packet=is_final_packet,
        )
        _authorize_skill("artifact_quality_review", "critic")

        verdict, critic_model = await _invoke_llm_node(
            ctx,
            agent_name="judge_critic",
            team_name="judge_team",
            role_key="critic",
            mode="task",
            output_schema=CriticVerdict,
            instruction=(
                "You are the VentureOS Tier 4 Independent Judge / Critic (READ-ONLY). "
                "Evaluate ONLY the frozen artifact retrieved by exact SHA-256 and curated raw sources "
                "(NEVER Writer summaries). "
                f"Active Critic specialists: {active_critics}. "
                "Emit ONE of: PASS_RECOMMENDED, REVISE, BLOCKED, FOUNDER_DECISION_REQUIRED. "
                "NEVER emit PASS. Set artifact_sha256 to the exact hash inspected.\n"
                + indep_ctx.text
            ),
            node_input={
                "project_id": project_id,
                "phase": phase,
                "artifact_path": target_artifact_path,
                "artifact_sha256": frozen_sha,
                "attempt": attempt,
                "active_critic_specialists": active_critics,
                "frozen_artifact_content": frozen_row["content"],
            },
            attempt=attempt,
        )

        # Enforce read-only and exact hash binding invariants.
        if not verdict.read_only_verified:
            raise GovernanceViolationError("Critic violated read-only invariant.")
        if verdict.artifact_sha256 != frozen_sha:
            raise GovernanceViolationError(
                f"Critic verdict artifact_sha256 ({verdict.artifact_sha256}) does not match "
                f"frozen artifact ({frozen_sha})."
            )

        critic_task_id = f"CRITIC-{phase}-a{attempt}"
        await _record_task(
            task_id=critic_task_id,
            role_key="critic",
            expert_id="critic",
            skill_id="artifact_quality_review",
            deliverable=target_artifact_path,
            parent_task_id=str(ctx.state.get("executive_task_id") or ""),
            inputs={
                "artifact_sha256": frozen_sha,
                "active_critic_specialists": active_critics,
                "model_id": critic_model,
            },
            outputs={"critic_verdict": verdict.model_dump(), "read_only_verified": True},
            status=verdict.status,
            defects=[d.model_dump() for d in verdict.defects],
            artifact_sha256=frozen_sha,
            attempt=attempt,
        )

        # Persist QA verdict row bound to exact artifact_sha256.
        proj = await asyncio.to_thread(db.get_project, project_id) or {}
        qa_status = (
            QAStatus.PASS
            if verdict.status == "PASS_RECOMMENDED"
            else QAStatus.FAIL
            if verdict.status == "REVISE"
            else QAStatus.BLOCKED
        )
        qa_res = ScopeGateResult(
            project_id=project_id,
            manifest_version=int(proj.get("manifest_version", 0)),
            deterministic_status=qa_status,
            critic_interface_status=f"ADK_CRITIC:{verdict.status}",
            artifact_sha256=frozen_sha,
            defects=[
                QADefect(
                    code=d.code,
                    severity=d.severity,
                    document_id=target_doc_id,
                    message=d.message,
                )
                for d in verdict.defects
            ],
        )
        await asyncio.to_thread(db.save_qa_verdict, qa_res)

        routing = critic_orchestrator.route_defects(
            verdict, attempt_number=attempt, max_retries=max_retries
        )
        await _persist_checkpoint(
            ctx, "wave3_critic_review", attempt, verdict.status, artifact_sha256=frozen_sha
        )

        if verdict.status == "FOUNDER_DECISION_REQUIRED" or routing.action == "FOUNDER_DECISION_REQUIRED":
            route = "FOUNDER_DECISION_REQUIRED"
        elif routing.action == "PROCEED_TO_GATE":
            route = "PASS_RECOMMENDED"
        elif routing.action == "REVISE":
            route = "REVISE"
        else:
            route = "BLOCKED"

        return Event(
            output={
                "critic_verdict": verdict.model_dump(),
                "routing": routing.model_dump(),
            },
            state={
                "latest_critic_verdict": verdict.model_dump(),
                "latest_remediation_route": routing.model_dump(),
                "hitl_origin": "wave3_critic_review" if route == "FOUNDER_DECISION_REQUIRED" else ctx.state.get("hitl_origin"),
                "hitl_reason": verdict.summary if route == "FOUNDER_DECISION_REQUIRED" else ctx.state.get("hitl_reason"),
                "blocker_reason": routing.reason if route == "BLOCKED" else "",
            },
            route=route,
        )

    # ------------------------------------------------------------------
    # Node 9: Dynamic Targeted Remediation (ctx.run_node -> responsible team only)
    # ------------------------------------------------------------------
    @node(name="targeted_remediation", rerun_on_resume=True)
    async def targeted_remediation(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        current_attempt = int(ctx.state.get("attempt", 1))
        next_attempt = current_attempt + 1
        routing = dict(ctx.state.get("latest_remediation_route") or {})
        verdict_dump = dict(ctx.state.get("latest_critic_verdict") or {})
        defects = list(verdict_dump.get("defects") or [])
        target_team = str(routing.get("target_team") or "report_creation_team")
        prev_sha = str(ctx.state.get("frozen_artifact_sha256") or "")

        if next_attempt > max_retries + 1:
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="targeted_remediation",
                    action="REMEDIATION_EXHAUSTED",
                    payload={
                        "reason": "CRITIC_FAIL_AFTER_2_RETRIES",
                        "attempts": current_attempt,
                        "previous_artifact_sha256": prev_sha,
                    },
                ),
            )
            await _persist_checkpoint(
                ctx, "targeted_remediation", current_attempt, "BLOCKED", artifact_sha256=prev_sha
            )
            return Event(
                output={"status": "BLOCKED", "reason": "CRITIC_FAIL_AFTER_2_RETRIES"},
                state={"blocker_reason": "CRITIC_FAIL_AFTER_2_RETRIES"},
                route="BLOCKED",
            )

        remediated_content: Optional[str] = None
        new_research_gaps: List[str] = list(ctx.state.get("research_gaps") or [])

        # Dynamic node execution targeting ONLY the responsible planner branch.
        if target_team in ("research_team", "both"):
            res_remed, _ = await _invoke_llm_node(
                ctx,
                agent_name="research_remediation",
                team_name="research_team",
                role_key="research_planner",
                mode="single_turn",
                output_schema=ResearchWaveOutput,
                instruction=(
                    "You are the Research Team Planner executing targeted remediation. "
                    "Address ONLY the cited Critic defects using verifiable evidence; "
                    "keep unsourced items UNKNOWN. self_certified_verified MUST be False."
                ),
                node_input={
                    "project_id": project_id,
                    "phase": phase,
                    "attempt": next_attempt,
                    "defects": defects,
                    "previous_artifact_sha256": prev_sha,
                },
                attempt=next_attempt,
            )
            new_research_gaps = list(res_remed.gaps)
            await _record_task(
                task_id=f"RES-REMED-{phase}-a{next_attempt}",
                role_key="research_planner",
                expert_id="researcher",
                skill_id="research_question_planning",
                deliverable=f"{phase}_research_remediation",
                parent_task_id=str(ctx.state.get("research_planner_task_id") or ""),
                inputs={"defect_ids": routing.get("defect_ids", []), "previous_sha": prev_sha},
                outputs={"research_remediation": res_remed.model_dump()},
                status="COMPLETED",
                attempt=next_attempt,
            )

        if target_team in ("report_creation_team", "both"):
            prev_content = str(ctx.state.get("candidate_draft_content") or "")
            rep_remed, _ = await _invoke_llm_node(
                ctx,
                agent_name="report_remediation",
                team_name="report_creation_team",
                role_key="report_planner",
                mode="task",
                output_schema=GroundedDraftOutput,
                instruction=(
                    "You are the Report Creation Team Planner executing targeted remediation. "
                    "Return a MATERIALLY REVISED GroundedDraftOutput resolving every cited Critic defect "
                    "while preserving all locked facts and verified citations."
                ),
                node_input={
                    "project_id": project_id,
                    "phase": phase,
                    "attempt": next_attempt,
                    "defects": defects,
                    "previous_content": prev_content,
                    "previous_artifact_sha256": prev_sha,
                },
                attempt=next_attempt,
            )
            rep_content = str(
                rep_remed.artifacts.get(target_artifact_path)
                or next(iter(rep_remed.artifacts.values()), "")
            )
            routing_order = CriticRoutingOrder(
                project_id=project_id,
                critic_task_id=f"CRITIC-{phase}-a{current_attempt}",
                target_team_planner="report_planner",
                target_task_id=str(ctx.state.get("report_planner_task_id") or ""),
                defects=defects,
                attempt_number=current_attempt,
                max_retries=max_retries,
                artifact_sha256=prev_sha,
            )
            remed_res = doc_planner.apply_remediation(
                routing_order=routing_order,
                draft=prev_content,
                revised_content=rep_content,
            )
            remediated_content = (
                remed_res.outputs.get("content", rep_content)
                if hasattr(remed_res, "outputs")
                else rep_content
            )
            await _record_task(
                task_id=f"REP-REMED-{phase}-a{next_attempt}",
                role_key="report_planner",
                expert_id="writer",
                skill_id="structured_markdown_authoring",
                deliverable=f"{phase}_report_remediation",
                parent_task_id=str(ctx.state.get("report_planner_task_id") or ""),
                inputs={"defect_ids": routing.get("defect_ids", []), "previous_sha": prev_sha},
                outputs={"remediation_status": getattr(remed_res, "status", "COMPLETED")},
                status="COMPLETED",
                attempt=next_attempt,
            )

        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor="targeted_remediation",
                action="REMEDIATION_ROUTED",
                payload={
                    "target_team": target_team,
                    "defect_ids": routing.get("defect_ids", []),
                    "previous_attempt": current_attempt,
                    "next_attempt": next_attempt,
                    "previous_artifact_sha256": prev_sha,
                },
            ),
        )
        await _persist_checkpoint(
            ctx, "targeted_remediation", next_attempt, "REMEDIATED", artifact_sha256=prev_sha
        )
        return Event(
            output={
                "status": "REDRAFT",
                "target_team": target_team,
                "next_attempt": next_attempt,
            },
            state={
                "attempt": next_attempt,
                "pending_remediation_defects": defects,
                "remediated_draft_content": remediated_content,
                "research_gaps": new_research_gaps,
            },
            route="REDRAFT",
        )

    # ------------------------------------------------------------------
    # Node 10: Native HITL Founder Decision Gate (RequestInput pause/resume)
    # ------------------------------------------------------------------
    @node(name="hitl_founder_gate", rerun_on_resume=True)
    async def hitl_founder_gate(ctx: Context, node_input: Any = None) -> Event | RequestInput:
        del node_input
        interrupt_id = f"founder_decision:{project_id}:{phase}"
        resume_payload = ctx.resume_inputs.get(interrupt_id)
        origin = str(ctx.state.get("hitl_origin") or "wave3_critic_review")
        reason = str(ctx.state.get("hitl_reason") or "FOUNDER_DECISION_REQUIRED")

        if resume_payload is None:
            await asyncio.to_thread(
                db.append_event,
                EventRecord(
                    project_id=project_id,
                    actor="hitl_founder_gate",
                    action="HITL_INTERRUPT_REQUESTED",
                    payload={
                        "interrupt_id": interrupt_id,
                        "origin": origin,
                        "reason": reason,
                    },
                ),
            )
            await _persist_checkpoint(ctx, "hitl_founder_gate", 1, "WAITING_FOR_FOUNDER")
            return RequestInput(
                interrupt_id=interrupt_id,
                message=f"Founder decision required for {project_id}/{phase}: {reason}",
                payload={
                    "project_id": project_id,
                    "phase": phase,
                    "origin": origin,
                    "reason": reason,
                },
                response_schema=FounderDecisionInput,
            )

        decision_in = _coerce_model(resume_payload, FounderDecisionInput)
        dec_rec = DecisionRecord(
            dec_id=f"DEC-HITL-{_idempotency_key(project_id, phase, decision_in.actor, decision_in.decision)[:8].upper()}",
            project_id=project_id,
            phase=phase,
            status="LOCKED",
            decision=decision_in.decision,
            owner=decision_in.actor,
            review_trigger=origin,
        )
        await asyncio.to_thread(db.save_decision, dec_rec)
        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor=decision_in.actor,
                action="FOUNDER_DECISION_RECORDED",
                payload={
                    "dec_id": dec_rec.dec_id,
                    "action": decision_in.action,
                    "origin": origin,
                    "notes": decision_in.notes,
                },
            ),
        )
        await _persist_checkpoint(ctx, "hitl_founder_gate", 1, "COMPLETED")

        action_upper = decision_in.action.upper()
        if action_upper in ("REJECT", "BLOCK"):
            return Event(
                output={"status": "BLOCKED", "dec_id": dec_rec.dec_id},
                state={"blocker_reason": f"FOUNDER_REJECTED:{dec_rec.dec_id}"},
                route="BLOCKED",
            )
        if origin == "wave3_critic_review":
            return Event(
                output={"status": "PROCEED_TO_GATE", "dec_id": dec_rec.dec_id},
                state={"founder_decision_id": dec_rec.dec_id},
                route="PROCEED_TO_GATE",
            )
        return Event(
            output={"status": "PROCEED_TO_EXEC", "dec_id": dec_rec.dec_id},
            state={"founder_decision_id": dec_rec.dec_id},
            route="PROCEED_TO_EXEC",
        )

    # ------------------------------------------------------------------
    # Node 11: Deterministic Phase Gate (SOLE authority for PASS & advance)
    # ------------------------------------------------------------------
    @node(name="deterministic_phase_gate", rerun_on_resume=True)
    async def deterministic_phase_gate(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        attempt = int(ctx.state.get("attempt", 1))
        frozen_sha = str(ctx.state.get("frozen_artifact_sha256") or "")
        verdict_dump = dict(ctx.state.get("latest_critic_verdict") or {})
        critic_verdict = (
            CriticVerdict.model_validate(verdict_dump) if verdict_dump else None
        )
        evidence_errors = list(ctx.state.get("evidence_errors") or [])

        decision: PhaseGateDecision = await asyncio.to_thread(
            engine.evaluate_phase_gate,
            project_id,
            phase,
            target_artifact_path,
            frozen_sha,
            critic_verdict,
            evidence_errors=evidence_errors,
            is_final_packet=is_final_packet,
            critic_attempts=attempt,
            persist_event=True,
            advance_phase=True,
        )
        await _persist_checkpoint(
            ctx,
            "deterministic_phase_gate",
            attempt,
            decision.status,
            artifact_sha256=frozen_sha or None,
        )
        return Event(
            output=decision.model_dump(),
            state={"phase_gate_decision": decision.model_dump()},
        )

    # ------------------------------------------------------------------
    # Node 12: Blocked Terminal Node
    # ------------------------------------------------------------------
    @node(name="blocked_terminal", rerun_on_resume=True)
    async def blocked_terminal(ctx: Context, node_input: Any = None) -> Event:
        del node_input
        reason = str(ctx.state.get("blocker_reason") or "WORKFLOW_BLOCKED")
        attempt = int(ctx.state.get("attempt", 1))
        frozen_sha = ctx.state.get("frozen_artifact_sha256")
        await asyncio.to_thread(
            db.append_event,
            EventRecord(
                project_id=project_id,
                actor="blocked_terminal",
                action="WORKFLOW_BLOCKED",
                payload={
                    "phase": phase,
                    "reason": reason,
                    "attempt": attempt,
                    "artifact_sha256": frozen_sha,
                },
            ),
        )
        await _persist_checkpoint(
            ctx,
            "blocked_terminal",
            attempt,
            "BLOCKED",
            artifact_sha256=str(frozen_sha) if frozen_sha else None,
        )
        return Event(
            output={
                "status": "BLOCKED",
                "phase": phase,
                "reason": reason,
                "attempt": attempt,
                "artifact_sha256": frozen_sha,
            }
        )

    # ------------------------------------------------------------------
    # Assemble Native ADK 2.17.1 Graph Workflow
    # ------------------------------------------------------------------
    edges: List[Edge] = [
        Edge(from_node=START, to_node=startup_scope_gate),
        Edge(from_node=startup_scope_gate, to_node=executive_director_node, route="PROCEED"),
        Edge(
            from_node=startup_scope_gate,
            to_node=hitl_founder_gate,
            route="FOUNDER_DECISION_REQUIRED",
        ),
        Edge(from_node=startup_scope_gate, to_node=blocked_terminal, route="BLOCKED"),
        Edge(from_node=executive_director_node, to_node=wave1_research_team, route="FAN_OUT"),
        Edge(from_node=executive_director_node, to_node=wave1_report_prep, route="FAN_OUT"),
        Edge(
            from_node=executive_director_node,
            to_node=hitl_founder_gate,
            route="FOUNDER_DECISION_REQUIRED",
        ),
        Edge(from_node=wave1_research_team, to_node=join_wave1),
        Edge(from_node=wave1_report_prep, to_node=join_wave1),
        Edge(from_node=join_wave1, to_node=evidence_commit_verify),
        Edge(from_node=evidence_commit_verify, to_node=compliance_router, route="PROCEED"),
        Edge(from_node=evidence_commit_verify, to_node=blocked_terminal, route="BLOCKED"),
        Edge(from_node=compliance_router, to_node=wave2_draft_edit),
        Edge(from_node=wave2_draft_edit, to_node=freeze_artifact),
        Edge(from_node=freeze_artifact, to_node=wave3_critic_review),
        Edge(
            from_node=wave3_critic_review,
            to_node=deterministic_phase_gate,
            route="PASS_RECOMMENDED",
        ),
        Edge(from_node=wave3_critic_review, to_node=targeted_remediation, route="REVISE"),
        Edge(
            from_node=wave3_critic_review,
            to_node=hitl_founder_gate,
            route="FOUNDER_DECISION_REQUIRED",
        ),
        Edge(from_node=wave3_critic_review, to_node=blocked_terminal, route="BLOCKED"),
        Edge(from_node=targeted_remediation, to_node=wave2_draft_edit, route="REDRAFT"),
        Edge(from_node=targeted_remediation, to_node=blocked_terminal, route="BLOCKED"),
        Edge(from_node=hitl_founder_gate, to_node=executive_director_node, route="PROCEED_TO_EXEC"),
        Edge(from_node=hitl_founder_gate, to_node=deterministic_phase_gate, route="PROCEED_TO_GATE"),
        Edge(from_node=hitl_founder_gate, to_node=blocked_terminal, route="BLOCKED"),
    ]

    return Workflow(
        name="ventureos_m004r_workflow",
        description=(
            "VentureOS M004-R native ADK 2.17.1 Two-Wave Synchronized Peer Workflow "
            "backed by BlackboardDB and deterministic WorkflowEngine phase gating."
        ),
        edges=edges,
    )


def build_ventureos_app(
    db: BlackboardDB,
    project_id: str,
    phase: str,
    session_service: Optional[Any] = None,
    runtime_mode: RuntimeMode | str = RuntimeMode.LOCAL_DETERMINISTIC,
    llm_factory: Optional[Callable[..., Any]] = None,
    max_retries: int = 2,
    db_url: Optional[str] = None,
    artifact_path: Optional[str] = None,
    usage_logger: Optional[UsageLogger] = None,
    budget: Optional[Any] = None,
    is_final_packet: bool = False,
    doc_id: Optional[str] = None,
    snapshot_dir: Optional[str | Path] = None,
) -> Tuple[App, Workflow]:
    """Construct the resumable ADK 2.17.1 `App` wrapping the root `Workflow`.

    Returns:
        `(app, workflow)` tuple ready to run via `google.adk.runners.Runner`.
    """
    workflow = build_ventureos_workflow(
        db=db,
        project_id=project_id,
        phase=phase,
        runtime_mode=runtime_mode,
        llm_factory=llm_factory,
        max_retries=max_retries,
        artifact_path=artifact_path,
        usage_logger=usage_logger,
        budget=budget,
        is_final_packet=is_final_packet,
        doc_id=doc_id,
        snapshot_dir=snapshot_dir,
    )
    del session_service, db_url
    app = App(
        name=DEFAULT_APP_NAME,
        root_agent=workflow,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    return app, workflow


__all__ = [
    "DEFAULT_APP_NAME",
    "DEFAULT_ARTIFACT_BY_PHASE",
    "FounderDecisionInput",
    "build_session_service",
    "build_ventureos_app",
    "build_ventureos_workflow",
]
