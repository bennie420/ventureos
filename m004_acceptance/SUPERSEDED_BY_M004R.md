# Quarantine Notice: Prior M004 Acceptance Packet Superseded by M004-R

> **Status:** `SUPERSEDED_BY_M004R` — **DO NOT** cite files in this directory as governance sign-off or ADK 2.0 acceptance evidence.
> **Preservation Policy:** All original files in `m004_acceptance/` and `scratch_m004_live/` are retained **unmodified** strictly for forensic audit history.
> **Replacement Evidence Location:** `docs/m004r/` (generated directly from M004-R SQLite Blackboard exports, AST checks, and verified offline ADK 2.17.1 test runs).

## Summary of Material Inconsistencies Found in Prior M004 Evidence

1. **Contradictory Live-Execution Claims (`acceptance_matrix.md`, `quality_benchmark.json`):**
   - `acceptance_matrix.md` marks `E-01` and `E-02` as `PENDING` (*"Live `evals/test_m004_live.py` has not yet been executed with a live API key in this session."*).
   - Simultaneously, `acceptance_matrix.md` marks `E-04` and `E-06` as `PASS`, and `quality_benchmark.json` claims `"live_status": "EXECUTED"` without computing any live score (`deterministic_baseline`: `0.7` only).
   - `scratch_m004_live/02_Opportunity_and_Validation.md` carries **no linked run ID, ADK session ID, `ModelUsageRecord`, or Blackboard event** proving when or how it was produced.

2. **ADK & Blackboard Bypass in Live Eval (`evals/test_m004_live.py`):**
   - The prior `evals/test_m004_live.py` called `google.genai.Client(api_key=...).models.generate_content()` directly across 6 pytest functions sharing an in-memory module global `_SHARED: dict`.
   - It did **not** import or execute `google.adk`, `ventureos.adk_pipeline`, `BlackboardDB`, `WorkflowEngine`, or any team planner.

3. **Deprecated & Disconnected ADK Prototype (`ventureos/adk_pipeline.py`):**
   - Used deprecated template classes (`SequentialAgent`, `ParallelAgent`, `LoopAgent`) in `google-adk==2.17.1`.
   - Had zero imports from `ventureos.*`, ran `report_creation_team` concurrently with `research_team` with no `JoinNode` synchronization barrier, and ran `LoopAgent(max_iterations=3)` unconditionally without conditional exit routing.

4. **Non-Authoritative / Incomplete Artifact Evidence:**
   - `delegation_trace.json` recorded `"runtime_mode": "LOCAL_DETERMINISTIC"` with root and every child task still in `"status": "ASSIGNED"` (no persisted execution completions in SQLite Blackboard).
   - `negative_critic_test.json` reflected deterministic stub checks rather than an independent Critic reading a frozen artifact SHA-256 paired with genuine remediation.
   - `snapshot_sha256_report.json` hashed only **5** files inside `original_skill_snapshot/`, whereas the snapshot contains **58** files (full manifest captured in M004-R baseline).
   - `acceptance_matrix.md` (`E-13`) reported `51/51 passed in 32.19s`, whereas verified offline baseline execution via `python -m pytest tests --ignore=evals` completed in `43.97s`–`54.58s` (and bare `pytest` failed collection with `ModuleNotFoundError: No module named 'ventureos'` prior to adding root `pyproject.toml`).

5. **In-Production Synthetic Hooks Removed in M004-R:**
   - Prior M004 tests relied on production hooks (`simulate_missing_output` in `ventureos/skills/executor.py`, `inject_defects`/`inject_critic_defects` in `ventureos/agents/critic.py` and `ventureos/workflow/engine.py`) and stub remediation (`<!-- Remediation attempt N applied -->` in `ventureos/teams/document_planner.py`).

## Governance Rule Going Forward

M004-R acceptance evidence MUST be exported directly from executed SQLite `BlackboardDB` records, ADK 2.17.1 session checkpoints, AST compliance scans, and deterministic `pytest` logs — with zero unverified claims and zero cloud model calls unless explicitly authorized by the founder.
