"""Deterministic Phase 0-3 document assembly, packet export, open-items summary, and ZIP packaging."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Set

from ventureos.db.blackboard import BlackboardDB
from ventureos.qa.packet_checker import run_packet_checker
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


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_json_safe(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw or not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _as_dict(item: Any) -> Dict[str, Any]:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        dumped = item.model_dump(mode="json")
        return dumped if isinstance(dumped, dict) else {}
    return _parse_json_safe(item)


def _derive_runtime_mode(
    db: BlackboardDB,
    project_id: str,
    events: List[Dict[str, Any]],
) -> tuple[str, List[str]]:
    """Derive runtime_mode dynamically from Blackboard tasks and events (never hardcoded)."""
    modes: Set[str] = set()

    if hasattr(db, "list_tasks"):
        for task_row in db.list_tasks(project_id):
            row = _as_dict(task_row)
            for col in ("task_json", "result_json"):
                parsed = _parse_json_safe(row.get(col))
                mode = parsed.get("runtime_mode")
                if isinstance(mode, str) and mode.strip():
                    modes.add(mode.strip())

    for ev in events:
        payload = _parse_json_safe(_as_dict(ev).get("payload_json"))
        mode = payload.get("runtime_mode")
        if isinstance(mode, str) and mode.strip():
            modes.add(mode.strip())

    sorted_modes = sorted(modes)
    if len(sorted_modes) == 1:
        return sorted_modes[0], sorted_modes
    if len(sorted_modes) > 1:
        return "MIXED", sorted_modes
    return "UNKNOWN", []


def _export_real_assumptions_jsonl(
    db: BlackboardDB,
    project_id: str,
    out_path: Path,
) -> int:
    """Export real assumptions from Blackboard; NEVER inject synthetic placeholder rows."""
    if hasattr(db, "export_assumptions_jsonl"):
        return int(db.export_assumptions_jsonl(project_id, out_path))

    rows: List[Dict[str, Any]] = []
    if hasattr(db, "list_assumptions"):
        rows = [_as_dict(r) for r in db.list_assumptions(project_id)]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, default=str) + "\n")
    return len(rows)


def _generate_open_items_summary(
    db: BlackboardDB,
    project_id: str,
    out_path: Path,
) -> Dict[str, Any]:
    """Generate 99_Open_Items_Summary.md strictly from real Blackboard open/unverified records."""
    open_claims: List[str] = []
    open_assumptions: List[str] = []
    provisional_decisions: List[str] = []
    unverified_citations: List[str] = []
    blocked_or_revise_qa: List[str] = []

    if hasattr(db, "list_claims"):
        for raw_c in db.list_claims(project_id):
            c = _as_dict(raw_c)
            cls = str(c.get("classification") or c.get("evidence_class") or "UNKNOWN").upper()
            if cls in {"UNKNOWN", "ASSUMED", "INFERRED", "CONFLICTED", "FOUNDER_INPUT"}:
                open_claims.append(f"- `{c.get('claim_id', 'CLM-UNKNOWN')}` [{cls}]: {c.get('text', '')}")

    if hasattr(db, "list_assumptions"):
        for raw_a in db.list_assumptions(project_id):
            a = _as_dict(raw_a)
            status = str(a.get("status", "OPEN")).upper()
            if status not in {"VERIFIED", "CLOSED", "RETIRED"}:
                open_assumptions.append(
                    f"- `{a.get('assumption_id', 'ASM-UNKNOWN')}` [{status}]: {a.get('statement', '')}"
                )

    if hasattr(db, "list_decisions"):
        for raw_d in db.list_decisions(project_id):
            d = _as_dict(raw_d)
            payload = _parse_json_safe(d.get("payload_json")) or d
            status = str(payload.get("status", "")).upper()
            if status in {"PROVISIONAL", "OPEN", "PENDING"}:
                provisional_decisions.append(
                    f"- `{payload.get('dec_id', d.get('dec_id', 'DEC-UNKNOWN'))}` "
                    f"[{status}]: {payload.get('summary') or payload.get('decision') or ''}"
                )

    if hasattr(db, "list_citations"):
        for raw_cit in db.list_citations(project_id):
            cit = _as_dict(raw_cit)
            payload = _parse_json_safe(cit.get("payload_json")) or cit
            status = str(payload.get("verification_status", "UNKNOWN")).upper()
            if status in {"UNKNOWN", "UNVERIFIED", "ASSUMED", "CONFLICTED"}:
                unverified_citations.append(
                    f"- `{payload.get('citation_id', cit.get('citation_id', 'CIT-UNKNOWN'))}` "
                    f"[{status}]: {payload.get('url_or_ref', 'NONE')}"
                )

    if hasattr(db, "list_qa_verdicts"):
        for raw_qa in db.list_qa_verdicts(project_id):
            qa = _as_dict(raw_qa)
            det_status = str(qa.get("deterministic_status", "")).upper()
            crit_status = str(qa.get("critic_interface_status", "")).upper()
            if det_status in {"BLOCKED", "FAIL", "REVISE"} or crit_status in {"BLOCKED", "REVISE", "FAIL"}:
                blocked_or_revise_qa.append(
                    f"- Verdict `{qa.get('id', '?')}` "
                    f"(deterministic=`{det_status}`, critic=`{crit_status}`)"
                )

    lines = [
        "# 99 Open Items Summary",
        "",
        f"- **Project Name:** `{project_id}`",
        "- **Version:** `1.0`",
        f"- **Preparation Date:** `{utc_now_iso()}`",
        "- **Confidentiality:** `INTERNAL_WORKING_DRAFT`",
        "",
        "Generated strictly from recorded Blackboard open, unknown, assumed, provisional, "
        "and blocked items.",
        "",
        "## Open / Unverified Claims",
        *(open_claims or ["- None recorded in Blackboard `claims` table."]),
        "",
        "## Open Assumptions",
        *(open_assumptions or ["- None recorded in Blackboard `assumptions` table."]),
        "",
        "## Unverified / Unknown Citations",
        *(unverified_citations or ["- None recorded with unverified/unknown status."]),
        "",
        "## Provisional / Pending Decisions",
        *(provisional_decisions or ["- None recorded with PROVISIONAL/PENDING status."]),
        "",
        "## Blocked / Revise QA Verdicts",
        *(blocked_or_revise_qa or ["- None recorded with BLOCKED/REVISE/FAIL status."]),
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "open_items_summary_path": str(out_path),
        "counts": {
            "open_claims": len(open_claims),
            "open_assumptions": len(open_assumptions),
            "unverified_citations": len(unverified_citations),
            "provisional_decisions": len(provisional_decisions),
            "blocked_or_revise_qa": len(blocked_or_revise_qa),
        },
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


def package_packet_zip(
    packet_dir: str | Path,
    zip_path: str | Path,
) -> Dict[str, Any]:
    """Package exported packet files deterministically into a verified ZIP archive."""
    root = Path(packet_dir).resolve()
    target_zip = Path(zip_path).resolve()
    target_zip.parent.mkdir(parents=True, exist_ok=True)

    file_entries: List[Dict[str, Any]] = []
    with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(p for p in root.rglob("*") if p.is_file()):
            if file_path.resolve() == target_zip:
                continue
            arcname = file_path.relative_to(root).as_posix()
            zf.write(file_path, arcname=arcname)
            file_entries.append(
                {
                    "path": arcname,
                    "bytes": file_path.stat().st_size,
                    "sha256": _sha256_file(file_path),
                }
            )

    with zipfile.ZipFile(target_zip, "r") as zf:
        corrupt_member = zf.testzip()

    manifest_sha256 = _sha256_bytes(
        json.dumps(file_entries, sort_keys=True).encode("utf-8")
    )
    zip_sha256 = _sha256_file(target_zip)
    return {
        "zip_path": str(target_zip),
        "zip_sha256": zip_sha256,
        "manifest_sha256": manifest_sha256,
        "file_count": len(file_entries),
        "integrity_ok": corrupt_member is None,
        "corrupt_member": corrupt_member,
        "files": file_entries,
    }


def export_packet(
    db: BlackboardDB,
    project_id: str,
    out_dir: str | Path,
    *,
    run_checker: bool = True,
) -> Dict[str, Any]:
    """Export artifacts, Blackboard JSONL files, open-items summary, manifests, and QA report."""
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
    asm_count = _export_real_assumptions_jsonl(db, project_id, bb_dir / "assumptions.jsonl")

    open_items = _generate_open_items_summary(db, project_id, root / "99_Open_Items_Summary.md")

    events = db.list_events(project_id)
    runtime_mode, runtime_modes = _derive_runtime_mode(db, project_id, events)

    checker_result = None
    qa_report_path = qa_dir / "check_report.json"
    if run_checker:
        checker_result = run_packet_checker(root, qa_report_path)

    execution_manifest: Dict[str, Any] = {
        "project_id": project_id,
        "runtime_mode": runtime_mode,
        "runtime_modes": runtime_modes,
        "exported_at": utc_now_iso(),
        "event_count": len(events),
        "artifacts_count": len(doc_manifest),
        "open_items_summary_generated": True,
        "open_items_counts": open_items["counts"],
        "qa_report_path": str(qa_report_path) if checker_result is not None else None,
        "qa_status": (
            "PASS" if (checker_result is not None and checker_result.passed) else
            ("BLOCKED" if checker_result is not None else "NOT_RUN")
        ),
    }
    evidence_manifest = {
        "project_id": project_id,
        "citations_exported": cit_count,
        "decisions_exported": dec_count,
        "assumptions_exported": asm_count,
        "note": "No fabricated citations or assumptions; unsourced claims remain UNKNOWN or ASSUMED.",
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
        "open_items_summary": open_items,
        "packet_checker_result": checker_result.model_dump() if checker_result else None,
    }
