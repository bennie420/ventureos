---
name: venture-launch-packet-creation
description: Transform product intake briefs, PRDs, research, and supporting materials into a reconciled, evidence-based Venture Launch Packet using a 4-tier Blackboard multi-agent workflow (Executive, Researcher, Writer/Editor, Critic).
---

# Venture Launch Packet Creation (v2 — M365 Copilot Compatible)

## Mission
Coordinate a 4-tier specialist workflow via a disk-backed Blackboard (`blackboard/state.json`, `citations.jsonl`, `decisions.jsonl`, and `phase_manifest.md`) to turn raw intake into a reconciled, cited, PDF-ready Venture Launch Packet (17 core Markdown deliverables + 5 appendices + terminal `99_Open_Items_Summary.md`).

## Agent Topology (`agents/`)
- **Tier 1 — Executive (`agents/executive.yaml`):** Orchestration, delegation, `decisions.jsonl` locks, `auto_continue` progression, terse telemetry, and terminal `99_Open_Items_Summary.md` assembly. **Does not draft packet prose.**
- **Tier 2 — Researcher / Explorer (`agents/researcher.yaml`):** Source discovery, claim-level provenance (`citations.jsonl`), evidence grading, contradiction hunting, and `appendices/B_Research_Gaps.md`.
- **Tier 3a — Writer (`agents/writer.yaml`):** Gap-free batch drafting of assigned deliverables from locked Blackboard facts and `blackboard/phase_manifest.md`.
- **Tier 3b — Editor (`agents/editor.yaml`):** Deduplication, formatting, terminology/unit alignment, and filler removal under a **strict mutation lock** (cannot alter numbers, formulas, `VF-XXX`, or `citation_id` bindings).
- **Tier 4 — Critic / QA Gate (`agents/critic.yaml`):** Independent read-only adversarial validator with zero schedule pressure. Runs `scripts/check_packet.py --phase <phase>` after every phase; caps remediation loops at **2 retries** before issuing `BLOCKED`.

## Script Tooling (`scripts/`)
- **Log & render citations:** `python scripts/populate_citations.py <packet_dir> --add --claim-id CLM-XXX --source-type <type> --url-or-ref <ref> --status <status> --note "<note>"`
- **Log & render decisions:** `python scripts/populate_decisions.py <packet_dir> --add --phase <phase> --status <LOCKED|PROVISIONAL|SUPERSEDED> --decision "<text>" --rejected "<opt>" --citation-id CIT-XXX --review-trigger "<trigger>"`
- **Build terminal open-items sheet:** `python scripts/build_open_items.py <packet_dir> --project-name "<name>" --version "<ver>"`
- **Gate any phase:** `python scripts/check_packet.py <packet_dir> --phase <phase_0..phase_7|all> --strict-playbook --report <packet_dir>/blackboard/check_<phase>.json`

## Auto-Continue & Zero-Filler Execution
Follow `references/phased-workflow.md` sequentially from `phase_0` through `phase_7`.
- **Auto-continue by default:** Do not stop and ask for confirmation between phases.
- **Pause only on hard blockers:** `MISSING_REQUIRED_INTAKE`, `CRITIC_FAIL_AFTER_2_RETRIES`, `FINANCIAL_RECONCILIATION_HARD_FAIL`, or `FOUNDER_DECISION_REQUIRED`.
- **Terse status stamp only:** Between phases, emit only:
  ```text
  [PHASE {N} | STATUS: PASS|FAIL|BLOCKED]
  Artifacts: <files written>
  Validator: check_packet.py exit <code> | Critic: <PASS|FAIL|BLOCKED>
  Open items added: <count> | Next: <phase_N+1 (auto) | HALT>
  ```

## Core Rules
- **Single source of truth:** Never quietly change a shared number or assumption in a later file; update `blackboard/state.json` and log a `DEC-XXX` record via `populate_decisions.py`.
- **No fabrication:** Never invent market sizes, demand, revenue, traction, competitor capabilities, grants, contacts, legal compliance, or citations. Only use public professional contact routes.
- **Honest labeling:** Clearly separate `VERIFIED` / `SUPPORTED` facts from `INFERRED`, `ASSUMED`, and `UNKNOWN` items.
- **AI & legal boundaries:** Cover safety, privacy, bias, transparency, human oversight, and misuse for AI products. Require qualified review for legal, tax, accounting, and regulatory judgments. AI coding-agent instructions require human approval for production deployment, purchases, stakeholder contact, data access, credentials, binding commitments, and scope changes.

## Reference Files
- `blackboard/phase_manifest.md`: Nested Phase -> Report/Artifact -> Goal & Must-Haves checklist.
- `references/phased-workflow.md`: Exact Phase 0–7 execution sequence, agent handoffs, script triggers, readiness score formula, and change control.
- `references/document-specifications.md`: Detailed content scope for each packet document.
- `references/financial-reconciliation.md`: Canonical financial inputs, identities, scenario checks, and release gates.
- `references/quality-and-delivery.md`: Evidence grading, formatting, research, and QA standards.
- `knowledge/registry.yaml`: Domain playbook and rubric registry.