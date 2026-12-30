"""Compatibility validator for the immutable original_skill_snapshot directory.

Does NOT modify any file inside original_skill_snapshot/. Fixes the nested path
assumption found in original_skill_snapshot/validate_handoff.py by resolving
scripts/check_packet.py and references/financial-reconciliation.md directly
relative to the snapshot directory.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Dict, List

from pydantic import BaseModel, Field

DEFAULT_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / "original_skill_snapshot"


class SkillSnapshotValidationReport(BaseModel):
    snapshot_dir: str
    passed: bool
    definition_count: int = 0
    canonical_artifact_count: int = 0
    core_file_count: int = 0
    appendix_count: int = 0
    has_terminal_summary: bool = False
    has_qa_report: bool = False
    has_zip_package: bool = False
    retry_limit: int = 0
    check_packet_exists: bool = False
    financial_reconciliation_exists: bool = False
    file_sha256_map: Dict[str, str] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_original_skill_snapshot(
    snapshot_dir: str | Path | None = None,
) -> SkillSnapshotValidationReport:
    """Validate original_skill_snapshot without modifying any file inside it."""
    p = Path(snapshot_dir) if snapshot_dir else DEFAULT_SNAPSHOT_DIR
    errors: List[str] = []

    reg_path = p / "VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json"
    check_packet_path = p / "scripts" / "check_packet.py"
    fin_rec_path = p / "references" / "financial-reconciliation.md"

    if not reg_path.is_file():
        return SkillSnapshotValidationReport(
            snapshot_dir=str(p),
            passed=False,
            errors=[f"Missing registry file: {reg_path}"],
        )

    r = json.loads(reg_path.read_text(encoding="utf-8"))
    items = r.get("definitions", [])
    ids = [x["id"] for x in items]
    expected_ids = {f"DOC-{i:03d}" for i in range(1, 82)}

    if len(items) != 81 or len(ids) != len(set(ids)):
        errors.append(f"Expected 81 unique definitions, got {len(items)}.")
    if set(ids) != expected_ids:
        errors.append("Definition IDs do not match DOC-001..DOC-081.")

    canonical = r.get("canonical_skill_artifacts", [])
    paths = [x["canonical_path"] for x in canonical]
    if len(paths) != 25 or len(paths) != len(set(paths)):
        errors.append(f"Expected 25 unique canonical artifacts, got {len(paths)}.")

    core_count = sum(bool(re.match(r"^\d\d_", x)) for x in paths if not x.startswith("99_"))
    appendix_count = sum(x.startswith("appendices/") for x in paths)
    has_summary = "99_Open_Items_Summary.md" in paths
    has_qa = "scripts/check_packet.py JSON Report" in paths
    has_zip = "final ZIP package" in paths

    if core_count != 17:
        errors.append(f"Expected 17 core files, got {core_count}.")
    if appendix_count != 5:
        errors.append(f"Expected 5 appendices, got {appendix_count}.")
    if not has_summary:
        errors.append("Missing 99_Open_Items_Summary.md in canonical outputs.")
    if not has_qa:
        errors.append("Missing scripts/check_packet.py JSON Report in canonical outputs.")
    if not has_zip:
        errors.append("Missing final ZIP package in canonical outputs.")

    for c in canonical:
        if not c.get("original_specification_text") or not c.get("mapped_document_ids"):
            errors.append(f"Canonical artifact missing spec or mapping: {c.get('canonical_path')}")
        elif not all(i in ids for i in c["mapped_document_ids"]):
            errors.append(f"Canonical artifact maps unknown DOC ID: {c.get('canonical_path')}")

    retry_limit = int(r.get("global_skill_gates", {}).get("retry_limit", -1))
    if retry_limit != 2:
        errors.append(f"Expected retry_limit=2, got {retry_limit}.")

    check_exists = check_packet_path.is_file()
    fin_exists = fin_rec_path.is_file()
    if not check_exists:
        errors.append(f"Missing scripts/check_packet.py at {check_packet_path}")
    if not fin_exists:
        errors.append(f"Missing references/financial-reconciliation.md at {fin_rec_path}")

    tracked = [
        reg_path,
        p / "CANONICAL_SKILL_ARTIFACT_CONTRACT.json",
        check_packet_path,
        fin_rec_path,
        p / "SKILL.md",
    ]
    hashes = {
        str(f.relative_to(p)).replace("\\", "/"): _sha256(f)
        for f in tracked
        if f.is_file()
    }

    return SkillSnapshotValidationReport(
        snapshot_dir=str(p),
        passed=len(errors) == 0,
        definition_count=len(items),
        canonical_artifact_count=len(paths),
        core_file_count=core_count,
        appendix_count=appendix_count,
        has_terminal_summary=has_summary,
        has_qa_report=has_qa,
        has_zip_package=has_zip,
        retry_limit=retry_limit,
        check_packet_exists=check_exists,
        financial_reconciliation_exists=fin_exists,
        file_sha256_map=hashes,
        errors=errors,
    )
