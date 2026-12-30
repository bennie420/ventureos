"""Read-only subprocess wrapper for original_skill_snapshot/scripts/check_packet.py
plus VentureOS supplemental contract validator (DEF-11).

Leaves `original_skill_snapshot/scripts/check_packet.py` 100% untouched while checking:
1. The two canonical files omitted by `check_packet.py`:
   - `appendices/E_Citation_Packet.md`
   - `99_Open_Items_Summary.md`
2. `00_README.md` manifest references to both omitted files.
3. Canonical `01_Executive_Brief.md` dashboard labels from
   `CANONICAL_SKILL_ARTIFACT_CONTRACT.json` (L74-L82).

Verified upstream CLI signature:
    usage: check_packet.py [-h] [--report REPORT] packet_dir
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from pydantic import BaseModel, Field

DEFAULT_CHECKER_PATH = (
    Path(__file__).resolve().parents[2]
    / "original_skill_snapshot"
    / "scripts"
    / "check_packet.py"
)

OMITTED_CANONICAL_FILES = (
    "appendices/E_Citation_Packet.md",
    "99_Open_Items_Summary.md",
)

CANONICAL_DASHBOARD_LABELS = (
    "Overall Readiness",
    "Problem Readiness",
    "Solution Readiness",
    "Market Readiness",
    "Monetization Readiness",
    "Technical Readiness",
    "GTM Readiness",
    "Funding Readiness",
    "Operational/Governance Readiness",
)

LEGACY_CHECKER_DASHBOARD_LABELS = (
    "Problem Confidence",
    "Solution Confidence",
    "Market Confidence",
    "Monetization Confidence",
    "Go-to-Market Readiness",
)


class SupplementalValidationResult(BaseModel):
    passed: bool
    omitted_files_status: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    readme_manifest_checks: Dict[str, bool] = Field(default_factory=dict)
    canonical_dashboard_heading_present: bool = False
    missing_dashboard_labels: List[str] = Field(default_factory=list)
    legacy_label_drift: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class PacketCheckerResult(BaseModel):
    passed: bool
    exit_code: int
    report_path: str
    report_data: Dict[str, Any] = Field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""
    errors: List[str] = Field(default_factory=list)
    snapshot_passed: bool = False
    supplemental_passed: bool = False
    supplemental_findings: Dict[str, Any] = Field(default_factory=dict)


def validate_packet_supplemental(packet_dir: str | Path) -> SupplementalValidationResult:
    """Validate canonical VentureOS requirements omitted by upstream check_packet.py."""
    root = Path(packet_dir)
    errors: List[str] = []
    warnings: List[str] = []
    omitted_status: Dict[str, Dict[str, Any]] = {}

    for rel in OMITTED_CANONICAL_FILES:
        path = root / rel
        exists = path.is_file()
        if not exists:
            omitted_status[rel] = {"present": False, "has_title": False, "bytes": 0}
            errors.append(f"{rel}: missing canonical file omitted by upstream check_packet.py")
            continue
        text = path.read_text(encoding="utf-8-sig")
        has_title = bool(re.search(r"^#\s+\S+", text, re.M))
        size_bytes = len(text.encode("utf-8"))
        omitted_status[rel] = {
            "present": True,
            "has_title": has_title,
            "bytes": size_bytes,
        }
        if not has_title:
            errors.append(f"{rel}: missing document title heading")
        if size_bytes == 0:
            errors.append(f"{rel}: file is empty")

    readme_checks: Dict[str, bool] = {}
    readme = root / "00_README.md"
    if readme.is_file():
        readme_text = readme.read_text(encoding="utf-8-sig")
        for rel in OMITTED_CANONICAL_FILES:
            present_in_readme = rel in readme_text
            readme_checks[rel] = present_in_readme
            if not present_in_readme:
                errors.append(f"00_README.md: manifest missing canonical entry '{rel}'")
    else:
        for rel in OMITTED_CANONICAL_FILES:
            readme_checks[rel] = False
        warnings.append("00_README.md: missing; cannot verify supplemental manifest entries")

    exec_brief = root / "01_Executive_Brief.md"
    heading_ok = False
    missing_labels: List[str] = []
    legacy_drift: List[str] = []
    if exec_brief.is_file():
        brief_text = exec_brief.read_text(encoding="utf-8-sig")
        brief_low = brief_text.lower()
        heading_ok = "# Founder Decision Dashboard" in brief_text
        if not heading_ok:
            errors.append("01_Executive_Brief.md: missing exact '# Founder Decision Dashboard' heading")
        for label in CANONICAL_DASHBOARD_LABELS:
            if label.lower() not in brief_low:
                missing_labels.append(label)
                errors.append(
                    f"01_Executive_Brief.md: missing canonical dashboard label '{label}'"
                )
        for legacy in LEGACY_CHECKER_DASHBOARD_LABELS:
            if legacy.lower() in brief_low:
                legacy_drift.append(legacy)
        if legacy_drift:
            warnings.append(
                "01_Executive_Brief.md: contains legacy check_packet.py dashboard labels "
                f"({', '.join(legacy_drift)}) diverging from CANONICAL_SKILL_ARTIFACT_CONTRACT.json"
            )
    else:
        missing_labels = list(CANONICAL_DASHBOARD_LABELS)
        errors.append("01_Executive_Brief.md: missing; cannot validate canonical dashboard labels")

    return SupplementalValidationResult(
        passed=(len(errors) == 0),
        omitted_files_status=omitted_status,
        readme_manifest_checks=readme_checks,
        canonical_dashboard_heading_present=heading_ok,
        missing_dashboard_labels=missing_labels,
        legacy_label_drift=legacy_drift,
        errors=errors,
        warnings=warnings,
    )


def run_packet_checker(
    packet_dir: str | Path,
    report_path: str | Path,
    checker_path: str | Path | None = None,
    *,
    include_supplemental: bool = True,
) -> PacketCheckerResult:
    """Invoke check_packet.py read-only + VentureOS supplemental checks and fail closed."""
    checker = Path(checker_path) if checker_path else DEFAULT_CHECKER_PATH
    pkt = Path(packet_dir)
    rep = Path(report_path)
    rep.parent.mkdir(parents=True, exist_ok=True)

    if not checker.is_file():
        return PacketCheckerResult(
            passed=False,
            exit_code=-1,
            report_path=str(rep),
            errors=[f"Checker script not found: {checker}"],
            snapshot_passed=False,
            supplemental_passed=False,
        )

    proc = subprocess.run(
        [sys.executable, str(checker), str(pkt), "--report", str(rep)],
        capture_output=True,
        text=True,
        check=False,
    )

    report_data: Dict[str, Any] = {}
    errors: List[str] = []

    if rep.is_file():
        try:
            report_data = json.loads(rep.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Malformed checker JSON report: {exc}")
    else:
        errors.append("Checker did not produce expected JSON report file.")

    snapshot_passed = (proc.returncode == 0) and (len(errors) == 0)

    supplemental_passed = True
    supplemental_findings: Dict[str, Any] = {}
    if include_supplemental:
        supp = validate_packet_supplemental(pkt)
        supplemental_passed = supp.passed
        supplemental_findings = supp.model_dump()
        report_data["ventureos_supplemental"] = supplemental_findings
        if not supp.passed:
            errors.extend(supp.errors)
        if rep.is_file() and isinstance(report_data, dict):
            rep.write_text(json.dumps(report_data, indent=2) + "\n", encoding="utf-8")

    passed = snapshot_passed and supplemental_passed
    return PacketCheckerResult(
        passed=passed,
        exit_code=proc.returncode,
        report_path=str(rep),
        report_data=report_data,
        stdout=proc.stdout,
        stderr=proc.stderr,
        errors=errors,
        snapshot_passed=snapshot_passed,
        supplemental_passed=supplemental_passed,
        supplemental_findings=supplemental_findings,
    )
