"""Milestone 003 acceptance tests (12 locked tests: T-27 through T-38).

All tests run 100% locally under LOCAL_DETERMINISTIC with zero external model calls.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ventureos.agents.base import AgentTask, GovernanceViolationError
from ventureos.agents.editor import EditorAdapter
from ventureos.db.blackboard import BlackboardDB
from ventureos.experts.document_team import build_document_execution_plan
from ventureos.export.packet import export_packet
from ventureos.ingestion.service import classify_venture, ingest_files
from ventureos.qa.evidence_gate import (
    DocumentReadiness,
    EvidenceClaim,
    EvidenceClassification,
    evaluate_evidence_claims,
)
from ventureos.qa.fact_integrity import ProtectedFact, validate_fact_integrity
from ventureos.qa.packet_checker import run_packet_checker
from ventureos.registry.evaluator import instantiate_manifest
from ventureos.registry.loader import load_contracts
from ventureos.registry.skill_validator import validate_original_skill_snapshot
from ventureos.skills.executor import SkillExecutionRequest, SkillExecutor
from ventureos.workflow.engine import PhaseTransitionError, WorkflowEngine

CLAIMS = [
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
    brief.write_text("# Endcap XR\nExtended reality retail merchandising pilot.\n", encoding="utf-8")
    registry, contract = load_contracts()
    docs = ingest_files("endcap-xr", [brief])
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    db = BlackboardDB(tmp_path / "m003.db")
    db.store_registry(registry)
    db.store_canonical_contract(contract)
    db.create_project("endcap-xr", "Endcap XR", registry.version, contract.source_skill)
    for d in docs:
        db.save_source_document(d)
    db.save_classification(cls)
    db.save_manifest("endcap-xr", manifest, registry.version)
    return db, registry, contract, manifest


def test_t27_sequential_phase_0_to_3_execution(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        for ph in ("phase_0", "phase_1", "phase_2", "phase_3"):
            out = engine.run_phase("endcap-xr", ph, manifest, contract, CLAIMS)
            assert out["status"] == "PASS"
        arts = db.list_artifacts("endcap-xr")
        assert len(arts) == 10  # 3 (P0) + 3 (P1) + 3 (P2) + 1 (P3)


def test_t28_premature_phase_1_execution_rejected(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        with pytest.raises(PhaseTransitionError):
            engine.run_phase("endcap-xr", "phase_1", manifest, contract, CLAIMS)


def test_t29_locked_fact_or_citation_mutation_rejected() -> None:
    editor = EditorAdapter()
    base_fact = ProtectedFact(
        fact_id="VF-001",
        value="250000",
        unit="USD",
        currency="USD",
        period="initial_development",
        citation_id="CIT-001",
        evidence_classification="SUPPORTED",
    )
    mutated_fact = base_fact.model_copy(update={"citation_id": None})
    task = AgentTask(
        task_id="t29",
        project_id="endcap-xr",
        phase="phase_1",
        role_key="editor",
        expert_id="editor",
        deliverable="01_Executive_Brief.md",
        inputs={
            "artifacts": {"01_Executive_Brief.md": "Cost: $250,000."},
            "baseline_facts": [base_fact.model_dump()],
            "candidate_facts": [mutated_fact.model_dump()],
        },
    )
    res = editor.execute(task)
    assert res.status == "REVISE"
    assert res.outputs["mutation_lock_ok"] is False
    assert any(d["code"] == "MUTATION_LOCK_VIOLATION" for d in res.defects)


def test_t30_original_checker_subprocess_and_missing_checker(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    out_dir = tmp_path / "packet"
    with db:
        engine = WorkflowEngine(db)
        for ph in ("phase_0", "phase_1", "phase_2", "phase_3"):
            engine.run_phase("endcap-xr", ph, manifest, contract, CLAIMS)
        export_packet(db, "endcap-xr", out_dir)

    res = run_packet_checker(out_dir, out_dir / "qa" / "check_report.json")
    assert Path(res.report_path).is_file()
    # Original checker parses JSON report cleanly without modifying snapshot
    assert isinstance(res.report_data, dict)

    # Negative case: missing checker fails closed
    missing = run_packet_checker(out_dir, out_dir / "qa" / "missing.json", checker_path=tmp_path / "nope.py")
    assert missing.passed is False
    assert missing.exit_code == -1

    # Confirm original snapshot remains valid and unchanged
    assert validate_original_skill_snapshot().passed is True


def test_t31_idempotent_pipeline_replay_no_duplicates(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        engine.run_phase("endcap-xr", "phase_0", manifest, contract, CLAIMS)
        engine.run_phase("endcap-xr", "phase_0", manifest, contract, CLAIMS)
        assert len(db.list_artifacts("endcap-xr", phase="phase_0")) == 3


def test_t32_unsupported_quantitative_claims_remain_labeled(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    with db:
        engine = WorkflowEngine(db)
        engine.run_phase("endcap-xr", "phase_0", manifest, contract, CLAIMS)
        p1 = engine.run_phase("endcap-xr", "phase_1", manifest, contract, CLAIMS)
        brief = p1["artifacts"]["01_Executive_Brief.md"]
        assert "UNKNOWN" in brief
        assert "CLM-002" in brief


def test_t33_document_specific_expert_resolution(tmp_path: Path) -> None:
    _, _, contract, manifest = _setup_project(tmp_path)
    plan = build_document_execution_plan("endcap-xr", "DOC-071", "phase_0", manifest, contract)
    assert len(plan.selected_expert_ids) > 0
    assert len(plan.selected_skill_ids) > 0
    assert not plan.missing_capabilities


def test_t34_executable_skill_contract_and_authorization() -> None:
    from ventureos.skills.executor import SkillExecutionResult

    executor = SkillExecutor()

    # Unregistered handler must fail closed with BLOCKED
    unregistered = executor.execute(
        SkillExecutionRequest(
            project_id="endcap-xr",
            skill_id="citation_validation",
            expert_role="fact_checker",
        )
    )
    assert unregistered.status == "BLOCKED"

    # Explicit test handler returning PASS with output artifact IDs
    executor.register_handler(
        "citation_validation",
        lambda req: SkillExecutionResult(
            skill_id=req.skill_id,
            skill_version=req.skill_version,
            status="PASS",
            output_artifact_ids=[f"test:{req.skill_id}:checked"],
        ),
    )
    ok = executor.execute(
        SkillExecutionRequest(
            project_id="endcap-xr",
            skill_id="citation_validation",
            expert_role="fact_checker",
        )
    )
    assert ok.status == "PASS"
    assert len(ok.output_artifact_ids) > 0

    # Explicit test handler returning PASS with EMPTY outputs must convert to FAIL
    executor.register_handler(
        "citation_validation",
        lambda req: SkillExecutionResult(
            skill_id=req.skill_id,
            skill_version=req.skill_version,
            status="PASS",
            output_artifact_ids=[],
        ),
    )
    missing_out = executor.execute(
        SkillExecutionRequest(
            project_id="endcap-xr",
            skill_id="citation_validation",
            expert_role="fact_checker",
        )
    )
    assert missing_out.status == "FAIL"

    with pytest.raises(GovernanceViolationError):
        executor.execute(
            SkillExecutionRequest(
                project_id="endcap-xr",
                skill_id="scope_contract_validation",
                expert_role="writer",
            )
        )


def test_t35_evidence_classification_all_five_states() -> None:
    claims = [
        EvidenceClaim(claim_id="C1", text="Verified fact", classification=EvidenceClassification.VERIFIED, citation_id="CIT-1"),
        EvidenceClaim(claim_id="C2", text="Founder claim", classification=EvidenceClassification.FOUNDER_INPUT),
        EvidenceClaim(claim_id="C3", text="Assumed rate", classification=EvidenceClassification.ASSUMED),
        EvidenceClaim(claim_id="C4", text="Open item", classification=EvidenceClassification.UNKNOWN),
        EvidenceClaim(claim_id="C5", text="Disputed stat", classification=EvidenceClassification.CONFLICTED),
    ]
    res = evaluate_evidence_claims(claims)
    assert res.counts == {
        "VERIFIED": 1,
        "FOUNDER_INPUT": 1,
        "ASSUMED": 1,
        "UNKNOWN": 1,
        "CONFLICTED": 1,
    }
    assert res.readiness == DocumentReadiness.REVIEW_REQUIRED


def test_t36_fact_units_periods_qualifications_protected() -> None:
    base = ProtectedFact(
        fact_id="VF-010",
        value="250000",
        unit="USD",
        currency="USD",
        period="initial_development",
        qualification="one_time",
        citation_id="CIT-010",
    )
    changed_period = base.model_copy(update={"period": "annually"})
    res = validate_fact_integrity([base], [changed_period])
    assert res.ok is False
    assert any(d["field"] == "period" for d in res.defects)


def test_t37_export_manifests_complete_and_consistent(tmp_path: Path) -> None:
    db, _, contract, manifest = _setup_project(tmp_path)
    out_dir = tmp_path / "packet_export"
    with db:
        engine = WorkflowEngine(db)
        for ph in ("phase_0", "phase_1", "phase_2", "phase_3"):
            engine.run_phase("endcap-xr", ph, manifest, contract, CLAIMS)
        export_packet(db, "endcap-xr", out_dir)

    doc_man = json.loads((out_dir / "manifests" / "document_manifest.json").read_text(encoding="utf-8"))
    exec_man = json.loads((out_dir / "manifests" / "execution_manifest.json").read_text(encoding="utf-8"))
    ev_man = json.loads((out_dir / "manifests" / "evidence_manifest.json").read_text(encoding="utf-8"))

    assert len(doc_man) == 10
    assert exec_man["artifacts_count"] == 10
    assert exec_man["runtime_mode"] == "LOCAL_DETERMINISTIC"
    assert ev_man["citations_exported"] >= 1
    assert (out_dir / "blackboard" / "citations.jsonl").is_file()
    assert (out_dir / "blackboard" / "decisions.jsonl").is_file()


def test_t38_missing_mandatory_specialist_capability_blocks(tmp_path: Path) -> None:
    _, _, contract, manifest = _setup_project(tmp_path)
    plan = build_document_execution_plan(
        "endcap-xr",
        "DOC-071",
        "phase_0",
        manifest,
        contract,
        extra_required_capabilities=["missing_regulatory_actuary"],
    )
    assert "missing_regulatory_actuary" in plan.missing_capabilities
