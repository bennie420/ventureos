"""Milestone 001 acceptance tests (local-only deterministic fixtures, zero external model calls).

Covers: T-01, T-02, T-03, T-04, T-09, T-16, T-17.
"""

from __future__ import annotations

from pathlib import Path

from ventureos.db.blackboard import BlackboardDB
from ventureos.ingestion.service import classify_venture, ingest_files
from ventureos.qa.scope_gate import render_scope_report_markdown, validate_scope
from ventureos.registry.evaluator import instantiate_manifest
from ventureos.registry.loader import get_mandatory_document_ids, load_contracts
from ventureos.schemas.models import QAStatus, SelectionValue


def _write_endcap_fixtures(tmp_path: Path) -> list[Path]:
    brief = tmp_path / "endcap_xr_brief.md"
    brief.write_text(
        "# Endcap XR\n"
        "Extended reality (XR) spatial computing platform for retail merchandising.\n"
        "Includes retail inventory/cart integration, software API, subscription pricing, "
        "and a planned store pilot.\n",
        encoding="utf-8",
    )
    notes = tmp_path / "unrelated_recipe_notes.txt"
    notes.write_text("Sourdough bread recipe: flour, water, salt.", encoding="utf-8")
    return [brief, notes]


def test_t01_ingestion_provenance_and_unrelated_exclusion(tmp_path: Path) -> None:
    files = _write_endcap_fixtures(tmp_path)
    docs = ingest_files("endcap-xr", files)
    assert len(docs) == 2

    ingested = [d for d in docs if d.extraction_status == "INGESTED"]
    excluded = [d for d in docs if d.extraction_status == "EXCLUDED"]
    assert len(ingested) == 1
    assert ingested[0].filename == "endcap_xr_brief.md"
    assert len(ingested[0].sha256) == 64

    assert len(excluded) == 1
    assert excluded[0].filename == "unrelated_recipe_notes.txt"
    assert excluded[0].exclusion_reason is not None and len(excluded[0].exclusion_reason) > 0


def test_t02_endcap_xr_classification_and_founder_override(tmp_path: Path) -> None:
    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls = classify_venture("endcap-xr", docs)
    assert "xr" in cls.venture_types
    assert "b2b2c" in cls.venture_types
    assert 0.0 < cls.confidence <= 1.0
    assert cls.founder_override is False

    overridden = classify_venture(
        "endcap-xr",
        docs,
        override_risk_flags=["regulated_data"],
        override_actor="chris_pahrman",
    )
    assert overridden.founder_override is True
    assert overridden.override_actor == "chris_pahrman"
    assert "regulated_data" in overridden.risk_flags


def test_t03_registry_and_contract_instantiation_separate_structures(tmp_path: Path) -> None:
    registry, contract = load_contracts()
    assert len(registry.definitions) == 81
    assert len(contract.artifacts) == 25

    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    assert len(manifest) == 81
    assert {m.document_id for m in manifest} == {d.id for d in registry.definitions}

    result = validate_scope("endcap-xr", 1, registry, contract, manifest)
    assert result.deterministic_status == QAStatus.PASS
    assert result.critic_interface_status == "INTERFACE_ONLY_NOT_AI_REVIEW"

    report = render_scope_report_markdown("endcap-xr", manifest, result)
    assert "INTERFACE_ONLY_NOT_AI_REVIEW" in report


def test_t04_exclude_without_reason_fails_scope_gate(tmp_path: Path) -> None:
    registry, contract = load_contracts()
    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    # Pick a non-canonical item and strip its exclusion reason
    target = next(m for m in manifest if not m.is_canonical_required)
    target.applicability = SelectionValue.NOT_APPLICABLE
    target.reason = ""

    result = validate_scope("endcap-xr", 1, registry, contract, manifest)
    assert result.deterministic_status == QAStatus.FAIL
    assert any(d.code == "EXCLUSION_WITHOUT_REASON" and d.document_id == target.document_id for d in result.defects)


def test_t09_sqlite_blackboard_restart_recovery(tmp_path: Path) -> None:
    db_path = tmp_path / "ventureos_test.db"
    registry, contract = load_contracts()
    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    with BlackboardDB(db_path) as db:
        db.store_registry(registry)
        db.store_canonical_contract(contract)
        db.create_project(
            "endcap-xr",
            "Endcap XR",
            registry_version=registry.version,
            contract_source=contract.source_skill,
        )
        for doc in docs:
            db.save_source_document(doc)
        db.save_classification(cls)
        v1 = db.save_manifest("endcap-xr", manifest, registry.version)
        assert v1 == 1
        events_before = len(db.list_events("endcap-xr"))

    # Simulate process restart by reopening DB from disk
    with BlackboardDB(db_path) as db2:
        proj = db2.get_project("endcap-xr")
        assert proj is not None
        assert proj["manifest_version"] == 1
        restored = db2.get_manifest("endcap-xr")
        assert len(restored) == 81
        assert len(db2.list_events("endcap-xr")) == events_before


def test_t16_reclassify_regulated_data_activates_and_invalidates(tmp_path: Path) -> None:
    registry, contract = load_contracts()
    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls_initial = classify_venture("endcap-xr", docs)
    manifest_v1 = instantiate_manifest("endcap-xr", registry, contract, cls_initial)

    # Simulate prior approvals on all items
    for item in manifest_v1:
        item.approval_status = "APPROVED"
        item.qa_verdict = QAStatus.PASS

    # Add regulated_data risk flag and reclassify
    cls_reg = classify_venture(
        "endcap-xr",
        docs,
        override_risk_flags=["regulated_data"],
        override_actor="chris_pahrman",
    )
    manifest_v2 = instantiate_manifest(
        "endcap-xr", registry, contract, cls_reg, previous_manifest=manifest_v1
    )

    activated = [
        m for m in manifest_v2 if "regulated_data risk trigger" in m.reason
    ]
    assert len(activated) > 0
    for item in activated:
        assert item.applicability == SelectionValue.REQUIRED

    invalidated = [
        m for m in manifest_v2 if m.approval_status == "INVALIDATED_BY_RECLASSIFICATION"
    ]
    assert len(invalidated) > 0


def test_t17_mandatory_canonical_output_cannot_be_excluded(tmp_path: Path) -> None:
    registry, contract = load_contracts()
    mandatory_ids = sorted(get_mandatory_document_ids(contract))
    assert len(mandatory_ids) > 0

    docs = ingest_files("endcap-xr", _write_endcap_fixtures(tmp_path))
    cls = classify_venture("endcap-xr", docs)
    manifest = instantiate_manifest("endcap-xr", registry, contract, cls)

    # Attempt to silently exclude a mandatory canonical skill output document
    target_id = mandatory_ids[0]
    for item in manifest:
        if item.document_id == target_id:
            item.applicability = SelectionValue.NOT_APPLICABLE
            item.reason = "Attempted exclusion"

    result = validate_scope("endcap-xr", 1, registry, contract, manifest)
    assert result.deterministic_status == QAStatus.FAIL
    assert any(
        d.code == "MANDATORY_CANONICAL_OUTPUT_EXCLUDED" and d.document_id == target_id
        for d in result.defects
    )
