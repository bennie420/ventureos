"""Milestone 002 acceptance tests (16 locked tests, 100% local deterministic runtime).

Covers:
T-05, T-06, T-07, T-08, T-10, T-11, T-14, T-18,
T-19, T-20, T-21, T-22, T-23, T-24, T-25, T-26.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ventureos.agents.base import AgentTask, GovernanceViolationError
from ventureos.agents.executive import ExecutiveAdapter
from ventureos.agents.writer import WriterAdapter
from ventureos.db.blackboard import BlackboardDB
from ventureos.experts.resolver import resolve_experts_and_skills
from ventureos.ingestion.service import classify_venture, ingest_files
from ventureos.registry.evaluator import instantiate_manifest
from ventureos.registry.loader import load_contracts
from ventureos.registry.skill_validator import validate_original_skill_snapshot
from ventureos.schemas.models import SelectionValue
from ventureos.workflow.engine import PhaseTransitionError, WorkflowEngine

SAMPLE_CLAIMS = [
    {
        "claim_id": "CLM-001",
        "text": "Endcap XR targets retail store merchandising pilots.",
        "source_ref": "intake/endcap_xr_brief.md",
        "source_type": "user_artifact",
        "evidence_class": "SUPPORTED",
    },
    {
        "claim_id": "CLM-002",
        "text": "Estimated addressable XR retail market is $12B.",
        "source_ref": None,
        "requires_source": True,
    },
]


def _setup_project(tmp_path: Path):
    brief = tmp_path / "endcap_xr_brief.md"
    brief.write_text(
        "# Endcap XR\nExtended reality retail merchandising platform with pilot.\n",
        encoding="utf-8",
    )
    registry, contract = load_contracts()
    docs = ingest_files("endcap-xr", [brief])
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    db = BlackboardDB(tmp_path / "m002.db")
    db.store_registry(registry)
    db.store_canonical_contract(contract)
    db.create_project("endcap-xr", "Endcap XR", registry.version, contract.source_skill)
    for d in docs:
        db.save_source_document(d)
    db.save_classification(cls)
    db.save_manifest("endcap-xr", manifest, registry.version)
    return db, registry, contract, manifest


def test_t05_executive_delegates_phase_0_research(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        out = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        delegated = out["executive_output"]["delegated_tasks"]
        roles = {d["role_key"] for d in delegated}
        assert roles == {"research_planner", "report_planner", "judge_orchestrator"}
        assert all("questions" in d and len(d["questions"]) > 0 for d in delegated)


def test_t06_typed_handoff_chain_and_audit_trail(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        out = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        assert out["status"] == "PASS"
        events = db.list_events("endcap-xr")
        actions = {e["action"] for e in events}
        assert "EXPERTS_AND_SKILLS_RESOLVED" in actions
        assert "TASK_EXECUTED" in actions
        assert "ARTIFACT_STORED" in actions
        assert "PHASE_GATE_DECIDED" in actions


def test_t07_phase_skipping_rejected(tmp_path: Path) -> None:
    db, _, _, _ = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        with pytest.raises(PhaseTransitionError):
            engine.transition_phase("endcap-xr", "phase_0", "phase_2")


def test_t08_retry_cap_blocks_after_three_failures(tmp_path: Path) -> None:
    from ventureos.agents.base import AgentResult
    from ventureos.agents.critic import IndependentCriticAdapter
    from ventureos.teams.models import CriticDefect, CriticVerdict

    class _RejectingCriticStub(IndependentCriticAdapter):
        """Test-harness-only Critic adapter emitting one persistent defect."""

        def execute(self, task: AgentTask) -> AgentResult:
            sha = str(task.inputs.get("artifact_sha256") or "test-sha")
            defect = CriticDefect(
                defect_id="DEF-TEST-001",
                code="SYNTHETIC_DEFECT",
                severity="HIGH",
                message="Unresolved defect.",
                critic_role="critic_orchestrator",
                target_team="report_creation_team",
                artifact_sha256=sha,
            )
            verdict = CriticVerdict(
                verdict_id=f"VRD-{task.task_id}",
                status="REVISE",
                artifact_sha256=sha,
                critic_role="critic_orchestrator",
                target_team="report_creation_team",
                defects=[defect],
                read_only_verified=True,
                runtime_mode="TEST_HARNESS",
                attempt_number=int(task.inputs.get("attempt", 1)),
                summary="Persistent test defect.",
            )
            return AgentResult(
                task_id=task.task_id,
                expert_id=self.expert_id,
                role_key=self.role_key,
                skill_id=task.skill_id,
                runtime_mode="TEST_HARNESS",
                status="REVISE",
                outputs={
                    "critic_verdict": verdict.model_dump(),
                    "read_only_verified": True,
                },
                defects=[defect.model_dump()],
            )

    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        engine.critic = _RejectingCriticStub()
        out = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        assert out["status"] == "BLOCKED"
        assert out["critic_attempts"] == 3  # initial + 2 retries
        assert len(out["defects"]) == 1


def test_t10_unsupported_claim_remains_unknown(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        out = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        appendix_a = out["artifacts"]["appendices/A_Assumptions_and_Evidence.md"]
        assert "`CLM-002` [UNKNOWN] (Citations: NONE)" in appendix_a
        assert "`CLM-001` [SUPPORTED] (Citations: CIT-001)" in appendix_a


def test_t11_writer_cannot_self_approve() -> None:
    writer = WriterAdapter()
    task = AgentTask(
        task_id="t11",
        project_id="endcap-xr",
        phase="phase_0",
        role_key="writer",
        expert_id="writer",
        deliverable="appendices/A_Assumptions_and_Evidence.md",
        inputs={"attempt_self_approve": True},
    )
    with pytest.raises(GovernanceViolationError):
        writer.execute(task)


def test_t14_idempotent_task_replay_no_duplicates(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        first = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        second = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        assert first["status"] == "PASS"
        assert second["status"] == "PASS"
        arts = db.list_artifacts("endcap-xr", phase="phase_0")
        assert len(arts) == 3  # exactly A, B, E — no duplicates


def test_t18_immutable_original_skill_snapshot_validation() -> None:
    report = validate_original_skill_snapshot()
    assert report.passed is True, report.errors
    assert report.definition_count == 81
    assert report.canonical_artifact_count == 25
    assert report.core_file_count == 17
    assert report.appendix_count == 5
    assert report.has_terminal_summary is True
    assert report.has_qa_report is True
    assert report.has_zip_package is True
    assert report.retry_limit == 2
    assert report.check_packet_exists is True
    assert report.financial_reconciliation_exists is True
    assert "SKILL.md" in report.file_sha256_map


def test_t19_expert_selection_matches_required_capabilities(tmp_path: Path) -> None:
    _, _, contract, manifest = _setup_project(tmp_path)
    plan = resolve_experts_and_skills("endcap-xr", "phase_0", manifest, contract)
    roles = {e.role_key for e in plan.selected_experts}
    assert {"executive", "researcher", "opposing_view", "fact_checker", "document_planner", "editor", "critic"}.issubset(roles)
    assert not plan.missing_mandatory_capabilities


def test_t20_skill_resolver_activates_only_applicable_skills(tmp_path: Path) -> None:
    _, _, contract, manifest = _setup_project(tmp_path)
    # Mark all non-canonical items NOT_APPLICABLE and ensure phase_0 skills resolve cleanly
    for m in manifest:
        if not m.is_canonical_required and m.phase != "phase_0":
            m.applicability = SelectionValue.NOT_APPLICABLE
    plan = resolve_experts_and_skills("endcap-xr", "phase_0", manifest, contract)
    assert len(plan.selected_skills) == 8
    assert all(s.matched_documents for s in plan.selected_skills)


def test_t21_unauthorized_skill_execution_rejected(tmp_path: Path) -> None:
    db, _, _, _ = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        writer = WriterAdapter()
        bad_task = AgentTask(
            task_id="t21",
            project_id="endcap-xr",
            phase="phase_0",
            role_key="writer",
            expert_id="writer",
            skill_id="scope_contract_validation",  # Critic-only skill
            deliverable="illegal_check",
        )
        with pytest.raises(GovernanceViolationError):
            engine.execute_authorized_skill(writer, bad_task)


def test_t22_missing_mandatory_capability_blocks_execution(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        out = engine.run_phase_0(
            "endcap-xr",
            manifest,
            contract,
            SAMPLE_CLAIMS,
            required_capabilities=["nonexistent_quantum_auditor"],
        )
        assert out["status"] == "BLOCKED"
        assert out["reason"] == "MISSING_MANDATORY_CAPABILITY"
        assert "nonexistent_quantum_auditor" in out["missing_capabilities"]


def test_t23_opposing_view_findings_independently_recorded(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        out = engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        challenges = out["opposing_challenges"]
        assert len(challenges) == len(SAMPLE_CLAIMS)
        assert all(c["source_role"] == "opposing_view" and c["independent_record"] is True for c in challenges)


def test_t24_expert_and_skill_versions_in_audit_trail(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        engine.run_phase_0("endcap-xr", manifest, contract, SAMPLE_CLAIMS)
        events = db.list_events("endcap-xr")
        task_events = [e for e in events if e["action"] == "TASK_EXECUTED"]
        assert len(task_events) > 0
        assert all("skill_version" in e["payload_json"] for e in task_events)
        assert all("LOCAL_DETERMINISTIC" in e["payload_json"] for e in task_events)


def test_t25_specialist_cannot_override_governance_boundaries() -> None:
    exec_adapter = ExecutiveAdapter()
    task = AgentTask(
        task_id="t25",
        project_id="endcap-xr",
        phase="phase_0",
        role_key="executive",
        expert_id="executive_director",
        deliverable="phase_0_gate",
        inputs={"attempt_set_phase_pass": True},
    )
    with pytest.raises(GovernanceViolationError):
        exec_adapter.execute(task)


def test_t26_expert_selection_is_deterministic_across_runs(tmp_path: Path) -> None:
    _, _, contract, manifest = _setup_project(tmp_path)
    plan_a = resolve_experts_and_skills("endcap-xr", "phase_0", manifest, contract)
    plan_b = resolve_experts_and_skills("endcap-xr", "phase_0", manifest, contract)
    assert plan_a.model_dump() == plan_b.model_dump()
