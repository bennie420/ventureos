#!/usr/bin/env python3
"""Append a citation to blackboard/citations.jsonl and regenerate appendices/E_Citation_Packet.md."""
import argparse
import json
from datetime import date
from pathlib import Path

VALID_STATUSES = ["VERIFIED", "SUPPORTED", "INFERRED", "ASSUMED", "UNKNOWN"]
VALID_TYPES = ["primary", "filing", "study", "vendor", "user_artifact"]


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def render_markdown(rows: list[dict], project_name: str, version: str) -> str:
    lines = [
        "# Appendix E — Citation Packet",
        "",
        f"- **Project Name:** {project_name}",
        f"- **Version:** {version}",
        f"- **Preparation Date:** {date.today().isoformat()}",
        "- **Confidentiality:** Internal Working Draft",
        "",
        "| Citation ID | Claim ID | Source Type | URL / Reference | Retrieved | Verification Status | Exact Note |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        note = str(r.get("exact_note", "")).replace("|", "\\|")
        ref = str(r.get("url_or_ref", "")).replace("|", "\\|")
        lines.append(
            f"| {r.get('citation_id','')} | {r.get('claim_id','')} | {r.get('source_type','')} | "
            f"{ref} | {r.get('retrieved_at','')} | {r.get('verification_status','')} | {note} |"
        )
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packet_dir", type=Path)
    ap.add_argument("--project-name", default="[TBD]")
    ap.add_argument("--version", default="0.1.0")
    ap.add_argument("--add", action="store_true", help="Append a new citation record before rendering")
    ap.add_argument("--citation-id", help="Optional explicit ID (auto-increments CIT-XXX if omitted)")
    ap.add_argument("--claim-id", default="CLM-000")
    ap.add_argument("--source-type", choices=VALID_TYPES, default="primary")
    ap.add_argument("--url-or-ref", default="")
    ap.add_argument("--status", choices=VALID_STATUSES, default="UNKNOWN")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    bb_path = args.packet_dir / "blackboard" / "citations.jsonl"
    out_md = args.packet_dir / "appendices" / "E_Citation_Packet.md"
    bb_path.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)

    rows = load_jsonl(bb_path)
    if args.add:
        cid = args.citation_id or f"CIT-{len(rows):03d}"
        record = {
            "citation_id": cid,
            "claim_id": args.claim_id,
            "source_type": args.source_type,
            "url_or_ref": args.url_or_ref,
            "retrieved_at": date.today().isoformat(),
            "verification_status": args.status,
            "exact_note": args.note,
        }
        rows.append(record)
        with bb_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        print(f"Added {cid} ({args.status})")

    out_md.write_text(render_markdown(rows, args.project_name, args.version), encoding="utf-8")
    print(f"Rendered {out_md} ({len(rows)} citations)")


if __name__ == "__main__":
    main()
