#!/usr/bin/env python3
"""Append a decision to blackboard/decisions.jsonl and regenerate appendices/D_Decision_Log.md."""
import argparse
import json
from datetime import date
from pathlib import Path

VALID_STATUSES = ["LOCKED", "PROVISIONAL", "SUPERSEDED"]


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def render_markdown(rows: list[dict], project_name: str, version: str) -> str:
    lines = [
        "# Appendix D — Comprehensive Decision Log",
        "",
        f"- **Project Name:** {project_name}",
        f"- **Version:** {version}",
        f"- **Preparation Date:** {date.today().isoformat()}",
        "- **Confidentiality:** Internal Working Draft",
        "",
        "| Decision ID | Date | Phase | Status | Decision | Options Rejected | Citations | Owner | Reconciliation Impact | Review Trigger |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        opts = "; ".join(r.get("options_rejected", [])) or "—"
        cits = ", ".join(r.get("citation_ids", [])) or "—"
        dec = str(r.get("decision", "")).replace("|", "\\|")
        trig = str(r.get("review_trigger", "")).replace("|", "\\|")
        lines.append(
            f"| {r.get('dec_id','')} | {r.get('date','')} | {r.get('phase','')} | {r.get('status','')} | "
            f"{dec} | {opts} | {cits} | {r.get('owner','')} | {r.get('reconciliation_impact','none')} | {trig} |"
        )
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packet_dir", type=Path)
    ap.add_argument("--project-name", default="[TBD]")
    ap.add_argument("--version", default="0.1.0")
    ap.add_argument("--add", action="store_true", help="Append a new decision before rendering")
    ap.add_argument("--dec-id", help="Optional explicit ID (auto-increments DEC-XXX if omitted)")
    ap.add_argument("--phase", default="phase_0_intake_and_research")
    ap.add_argument("--status", choices=VALID_STATUSES, default="PROVISIONAL")
    ap.add_argument("--decision", default="")
    ap.add_argument("--rejected", action="append", default=[], help="Rejected option (repeatable)")
    ap.add_argument("--citation-id", action="append", default=[], help="Supporting CIT-XXX (repeatable)")
    ap.add_argument("--owner", default="executive")
    ap.add_argument("--impact", default="none")
    ap.add_argument("--review-trigger", default="TBD")
    args = ap.parse_args()

    bb_path = args.packet_dir / "blackboard" / "decisions.jsonl"
    out_md = args.packet_dir / "appendices" / "D_Decision_Log.md"
    bb_path.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)

    rows = load_jsonl(bb_path)
    if args.add:
        did = args.dec_id or f"DEC-{len(rows):03d}"
        record = {
            "dec_id": did,
            "date": date.today().isoformat(),
            "phase": args.phase,
            "status": args.status,
            "decision": args.decision,
            "options_rejected": args.rejected,
            "citation_ids": args.citation_id,
            "owner": args.owner,
            "reconciliation_impact": args.impact,
            "review_trigger": args.review_trigger,
        }
        rows.append(record)
        with bb_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        print(f"Added {did} ({args.status})")

    out_md.write_text(render_markdown(rows, args.project_name, args.version), encoding="utf-8")
    print(f"Rendered {out_md} ({len(rows)} decisions)")


if __name__ == "__main__":
    main()
