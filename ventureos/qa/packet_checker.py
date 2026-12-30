"""Read-only subprocess wrapper for original_skill_snapshot/scripts/check_packet.py.

Verified CLI signature:
    usage: check_packet.py [-h] [--report REPORT] packet_dir
"""

from __future__ import annotations

import json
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


class PacketCheckerResult(BaseModel):
    passed: bool
    exit_code: int
    report_path: str
    report_data: Dict[str, Any] = Field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""
    errors: List[str] = Field(default_factory=list)


def run_packet_checker(
    packet_dir: str | Path,
    report_path: str | Path,
    checker_path: str | Path | None = None,
) -> PacketCheckerResult:
    """Invoke check_packet.py read-only and fail closed on errors or malformed JSON."""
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

    passed = (proc.returncode == 0) and (len(errors) == 0)
    return PacketCheckerResult(
        passed=passed,
        exit_code=proc.returncode,
        report_path=str(rep),
        report_data=report_data,
        stdout=proc.stdout,
        stderr=proc.stderr,
        errors=errors,
    )
