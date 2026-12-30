#!/usr/bin/env python3
"""Consolidate open questions, PROVISIONAL decisions, UNKNOWN/UNVERIFIED citations,
Critic defects, and playbook check findings into 99_Open_Items_Summary.md."""
import argparse
import json
import re
from datetime import date
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def extract_open_questions(gaps_md: Path) -> list[tuple[str, str]]:
    if not gaps_md.is_file():
        return []
    items = []
    for line in gaps_md.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"^\|\s*(Q-\d+)\s*\|\s*([^|]+)\|", line.strip())
        if m:
            items.append((m.group(1).strip(), m.group(2).strip()))
    return items


def load_critic_defects(bb_dir: Path) -> list[dict]:
    defects = []
    if not bb_dir.is_dir():
        return defects
    for f in sorted(bb_dir.glob("critic_gate_stage_*.json")):
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        for d in data.get("defects", []):
            defects.append({"source": f.name, **d})
    return defects


def load_playbook_findings(bb_dir: Path) -> list[dict]:
    findings = []
    if not bb_dir.is_dir():
        return findings
    for f in sorted(bb_dir.glob("check_*.json")):
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        for pf in data.get("playbook_findings", []):
            findings.append({"source": f.name, **pf})
    return findings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packet_dir", type=Path)
    ap.add_argument("--project-name", default="[TBD]")
    ap.add_argument("--version", default="0.1.0")
    args = ap.parse_args()

    bb_dir = args.packet_dir / "blackboard"
    citations = load_jsonl(bb_dir / "citations.jsonl")
    decisions = load_jsonl(bb_dir / "decisions.jsonl")
    open_qs = extract_open_questions(args.packet_dir / "appendices" / "B_Research_Gaps.md")
    defects = load_critic_defects(bb_dir)
    pb_findings = load_playbook_findings(bb_dir)

    provisional = [d for d in decisions if d.get("status") == "PROVISIONAL"]
    unverified = [c for c in citations if c.get("verification_status") in ("UNKNOWN", "ASSUMED", "INFERRED")]

    lines = [
        "# 99 — Open Items & Non-Finalized Decisions Summary",
        "",
        f"- **Project Name:** {args.project_name}",
        f"- **Version:** {args.version}",
        f"- **Preparation Date:** {date.today().isoformat()}",
        "- **Confidentiality:** Internal Working Draft",
        "",
        "## 1. Unresolved Open Questions (`Q-XXX`)",
        "| Question ID | Summary | Source |",
        "| :--- | :--- | :--- |",
    ]
    if open_qs:
        for qid, qtext in open_qs:
            lines.append(f"| {qid} | {qtext} | `appendices/B_Research_Gaps.md` |")
    else:
        lines.append("| — | No open `Q-XXX` rows parsed from `appendices/B_Research_Gaps.md` | — |")

    lines += [
        "",
        "## 2. Provisional / Non-Finalized Decisions (`DEC-XXX`)",
        "| Decision ID | Phase | Status | Summary | Review Trigger | Owner |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    if provisional:
        for d in provisional:
            lines.append(
                f"| {d.get('dec_id','')} | {d.get('phase','')} | {d.get('status','')} | "
                f"{str(d.get('decision','')).replace('|','\\|')} | {d.get('review_trigger','')} | {d.get('owner','')} |"
            )
    else:
        lines.append("| — | — | — | All logged decisions are LOCKED or SUPERSEDED | — | — |")

    lines += [
        "",
        "## 3. Unverified / Assumed / Unknown Citations (`CIT-XXX`)",
        "| Citation ID | Claim ID | Status | Source / Ref | Exact Note |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    if unverified:
        for c in unverified:
            lines.append(
                f"| {c.get('citation_id','')} | {c.get('claim_id','')} | {c.get('verification_status','')} | "
                f"{str(c.get('url_or_ref','')).replace('|','\\|')} | {str(c.get('exact_note','')).replace('|','\\|')} |"
            )
    else:
        lines.append("| — | — | — | All citations are VERIFIED or SUPPORTED | — |")

    lines += [
        "",
        "## 4. Conditional / Blocked Critic Defects & Playbook Findings",
        "| ID | Source | Severity | File | Issue | Assigned Role |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    combined = []
    for d in defects:
        combined.append((
            d.get("defect_id", ""),
            f"`{d.get('source', '')}`",
            d.get("severity", ""),
            d.get("file", ""),
            str(d.get("issue", "")).replace("|", "\\|"),
            d.get("assigned_role", "writer"),
        ))
    for pf in pb_findings:
        combined.append((
            pf.get("id", ""),
            f"`{pf.get('source', '')}`",
            pf.get("severity", "MAJOR"),
            pf.get("file", ""),
            str(pf.get("issue", "")).replace("|", "\\|"),
            "writer",
        ))
    if combined:
        for row in combined:
            lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} |")
    else:
        lines.append("| — | — | — | — | No Critic defects or playbook findings logged | — |")

    out_path = args.packet_dir / "99_Open_Items_Summary.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}: {len(open_qs)} open Qs, {len(provisional)} provisional decisions, {len(unverified)} unverified citations, {len(combined)} defects/findings")


if __name__ == "__main__":
    main()
