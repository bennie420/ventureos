# Phased Workflow, Multi-Agent Gates & Script Triggers (v2)

This document governs execution across **Phases 0–7** using the Blackboard (`blackboard/`), agent contracts (`agents/`), and helper scripts (`scripts/`).

## 1. Blackboard State Files
- `blackboard/state.json`: Tracks `packet_version`, `current_phase`, `auto_continue`, `max_critic_retries_per_phase: 2`, canonical `facts_register` (`VF-XXX`), and `phase_gates`.
- `blackboard/phase_manifest.md`: Defines every required deliverable and must-have per phase.
- `blackboard/citations.jsonl`: Append-only claim-level provenance ledger (rendered to `appendices/E_Citation_Packet.md`).
- `blackboard/decisions.jsonl`: Append-only decision log (`LOCKED | PROVISIONAL | SUPERSEDED`, rendered to `appendices/D_Decision_Log.md`).
- `blackboard/critic_gate_stage_<N>.json`: Independent Critic verdict and blocking defect list per phase.

## 2. Auto-Continue & Zero-Filler Contract
- `executive` advances automatically from Phase N to Phase N+1 whenever:
  1. `scripts/check_packet.py --phase phase_N` exits `0`, **and**
  2. `critic` writes `PASS` to `blackboard/critic_gate_stage_N.json`.
- If `check_packet.py` exits `1` or `critic` returns `FAIL`, route defects back to the assigned role (`researcher`, `writer`, or `editor`).
- **Retry cap:** Maximum **2 retries** per phase. On a 3rd failure:
  1. Run `python scripts/build_open_items.py <packet_dir>`.
  2. Set phase status to `BLOCKED` in `blackboard/state.json`.
  3. Halt auto-continue and surface only the blocking defect list.
- Emit **only** the 4-line status telemetry stamp between phases—no conversational recaps or filler prose.

## 3. Exact Phase 0–7 Execution Sequence

| Phase | Domain | Agents (Order) | Required Deliverables | Script Triggers |
| :--- | :--- | :--- | :--- | :--- |
| **`phase_0`** | Intake & Research Foundation | `executive` -> `researcher` -> `critic` | `appendices/A_Assumptions_and_Evidence.md`, `appendices/B_Research_Gaps.md`, `appendices/E_Citation_Packet.md` | `populate_citations.py --add` (per claim); `populate_decisions.py --add` (intake scope); `check_packet.py --phase phase_0` |
| **`phase_1`** | Executive & Validation | `writer` -> `editor` -> `critic` | `00_README.md`, `01_Executive_Brief.md`, `02_Opportunity_and_Validation.md` | `populate_decisions.py --add` (go/no-go verdict & key assumptions); `check_packet.py --phase phase_1` |
| **`phase_2`** | Business & Product | `writer` -> `editor` -> `critic` | `03_Business_Model.md`, `04_Business_Plan.md`, `05_Product_and_UX_Blueprint.md` | `populate_decisions.py --add` (selected model & MVP cut); `check_packet.py --phase phase_2` |
| **`phase_3`** | Build | `writer` -> `editor` -> `critic` | `06_Technical_Build_Packet.md` | `populate_decisions.py --add` (architecture/build-buy locks); `check_packet.py --phase phase_3` |
| **`phase_4`** | Market, Revenue & Launch | `writer` -> `editor` -> `critic` | `07_Market_and_Competition.md`, `08_Monetization_and_Financials.md`, `09_Go_to_Market.md`, `appendices/C_Financial_Assumptions.md` | `populate_citations.py --add` (market/pricing benchmarks); `check_packet.py --phase phase_4` + financial reconciliation audit |
| **`phase_5`** | Funding, Pitch & Relationships | `writer` -> `editor` -> `critic` | `10_Pitch_Deck.md`, `11_Fundraising_and_Grants.md`, `12_Partnership_and_Contact_Map.md`, `13_Outreach_Materials.md` | `populate_citations.py --add` (active grants/public contacts); `check_packet.py --phase phase_5` |
| **`phase_6`** | Governance & Execution | `writer` -> `editor` -> `critic` | `14_Risk_and_Compliance.md`, `15_Execution_Roadmap.md`, `16_AI_Agent_Instructions.md`, `appendices/D_Decision_Log.md` | `populate_decisions.py` (final render); `check_packet.py --phase phase_6` |
| **`phase_7`** | Reconciliation, QA & Delivery | `executive` -> `critic` | `99_Open_Items_Summary.md`, `blackboard/check_all.json`, final ZIP package | `build_open_items.py`; `check_packet.py --phase all --report blackboard/check_all.json` |

## 4. Readiness Score Rubric (8 Dimensions)
Score each dimension 0–100 based strictly on evidence maturity (`0–20` concept/unknown, `21–40` documented hypotheses, `41–60` qualitative discovery, `61–80` measured pilot, `81–100` repeatable validated operations):
- Problem Readiness (20%)
- Solution Readiness (15%)
- Market Readiness (15%)
- Monetization Readiness (15%)
- Technical Readiness (10%)
- GTM Readiness (10%)
- Funding Readiness (5%)
- Operational/Governance Readiness (10%)

`Overall Readiness = round(sum(weight * score))`. Cap any critical dimension lacking verified evidence at **40** and state the missing-evidence penalty explicitly. Scores measure evidence readiness, not probability of success.

## 5. Change Control
When a founder decision or upstream source changes:
1. Log a new `DEC-XXX` via `scripts/populate_decisions.py --add` (marking any superseded entry in `decisions.jsonl`).
2. Update `blackboard/state.json` `packet_version` and affected `VF-XXX` keys.
3. Re-run only the affected downstream phases (`writer` -> `editor` -> `critic`).
4. Re-run `scripts/build_open_items.py` and `scripts/check_packet.py --phase all`.
