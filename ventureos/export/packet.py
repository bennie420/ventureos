"""Deterministic Phase 1-3 document assembly & packet export with manifests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from ventureos.db.blackboard import BlackboardDB
from ventureos.schemas.models import utc_now_iso

PHASE_CORE_ARTIFACTS: Dict[str, List[str]] = {
    "phase_0": [
        "appendices/A_Assumptions_and_Evidence.md",
        "appendices/B_Research_Gaps.md",
        "appendices/E_Citation_Packet.md",
    ],
    "phase_1": [
        "00_README.md",
        "01_Executive_Brief.md",
        "02_Opportunity_and_Validation.md",
    ],
    "phase_2": [
        "03_Business_Model.md",
        "04_Business_Plan.md",
        "05_Product_and_UX_Blueprint.md",
    ],
    "phase_3": [
        "06_Technical_Build_Packet.md",
    ],
}


def assemble_phase_documents(
    project_id: str,
    phase: str,
    claims: List[Dict[str, Any]],
) -> Dict[str, str]:
    """Assemble deterministic working drafts grounded strictly in Blackboard claims.

    Zero fabricated figures: unsourced claims remain labeled UNKNOWN or ASSUMED.
    """
    evidence_lines = []
    for c in claims:
        cid = c.get("claim_id", "CLM-UNKNOWN")
        grade = c.get("evidence_class", "UNKNOWN")
        src = c.get("source_ref") or "NONE"
        evidence_lines.append(f"- `{cid}` [{grade}] (Source: `{src}`): {c.get('text', '')}")
    evidence_block = "\n".join(evidence_lines) if evidence_lines else "- No claims provided (UNKNOWN)."

    docs: Dict[str, str] = {}
    for rel_path in PHASE_CORE_ARTIFACTS.get(phase, []):
        title = Path(rel_path).stem.replace("_", " ")
        docs[rel_path] = (
            f"# {title}\n\n"
            f"- **Project:** `{project_id}`\n"
            f"- **Phase:** `{phase}`\n"
            f"- **Status:** `WORKING_DRAFT_LOCAL_DETERMINISTIC`\n\n"
            "## Evidence & Claims Referenced\n"
            f"{evidence_block}\n\n"
            "## Evidence Gaps & Unverified Items\n"
            "- Items lacking independent sources remain labeled `UNKNOWN` or `ASSUMED`.\n"
            "- Not represented as independently researched or investor-ready.\n"
        )
    return docs


def export_packet(
    db: BlackboardDB,
    project_id: str,
    out_dir: str | Path,
) -> Dict[str, Any]:
    """Export artifacts, Blackboard JSONL files, and the 3 M003 manifests."""
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    bb_dir = root / "blackboard"
    man_dir = root / "manifests"
    qa_dir = root / "qa"
    bb_dir.mkdir(exist_ok=True)
    man_dir.mkdir(exist_ok=True)
    qa_dir.mkdir(exist_ok=True)

    artifacts = db.list_artifacts(project_id)
    doc_manifest: List[Dict[str, Any]] = []
    for art in artifacts:
        target = root / art["artifact_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(art["content"], encoding="utf-8")
        doc_manifest.append(
            {
                "canonical_filename": art["artifact_path"],
                "phase": art["phase"],
                "sha256": art["sha256"],
                "qa_status": art["qa_status"],
            }
        )

    cit_count = db.export_citations_jsonl(project_id, bb_dir / "citations.jsonl")
    dec_count = db.export_decisions_jsonl(project_id, bb_dir / "decisions.jsonl")
    (bb_dir / "assumptions.jsonl").write_text("", encoding="utf-8")

    events = db.list_events(project_id)
    execution_manifest = {
        "project_id": project_id,
        "runtime_mode": "LOCAL_DETERMINISTIC",
        "exported_at": utc_now_iso(),
        "event_count": len(events),
        "artifacts_count": len(doc_manifest),
    }
    evidence_manifest = {
        "project_id": project_id,
        "citations_exported": cit_count,
        "decisions_exported": dec_count,
        "note": "No fabricated citations; unsourced claims remain UNKNOWN or ASSUMED.",
    }

    (man_dir / "document_manifest.json").write_text(
        json.dumps(doc_manifest, indent=2), encoding="utf-8"
    )
    (man_dir / "execution_manifest.json").write_text(
        json.dumps(execution_manifest, indent=2), encoding="utf-8"
    )
    (man_dir / "evidence_manifest.json").write_text(
        json.dumps(evidence_manifest, indent=2), encoding="utf-8"
    )

    return {
        "out_dir": str(root),
        "document_manifest": doc_manifest,
        "execution_manifest": execution_manifest,
        "evidence_manifest": evidence_manifest,
    }
