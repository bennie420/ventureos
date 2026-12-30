# VentureOS M004-R — Architecture Decision Record (ADR)

- **Status:** Implemented & Verified Offline (`64/64` pytest green, `-W error::DeprecationWarning`)
- **Branch:** `feat/m004r-adk2` (rollback baseline: `fc892f4` on `baseline/pre-m004r`)
- **ADK Version:** `google-adk==2.17.1` (Python `3.12.10`, `pydantic==2.13.4`, `sqlalchemy==2.0.52`, `aiosqlite==0.22.1`)
- **Cloud Model Calls:** **PROHIBITED / DISABLED** (`ADK_CLOUD_GEMINI` unconditionally raises `PermissionError`)

## Context

The prior M004 prototype passed 51 offline unit tests yet failed governance reconciliation because:
1. `ventureos/adk_pipeline.py` used deprecated `SequentialAgent`, `ParallelAgent`, and `LoopAgent` template classes with zero imports from `ventureos.*`, unguarded concurrent drafting, and an unconditional 3-iteration loop.
2. `ventureos/teams/*` ran strictly in memory, with stub remediation (`<!-- Remediation attempt N applied -->`) and heuristic substring benchmarks.
3. `evals/test_m004_live.py` bypassed ADK and `BlackboardDB` completely, calling `google.genai.Client` directly.
4. `m004_acceptance/acceptance_matrix.md` contradicted itself (`E-01`/`E-02` `PENDING` while `E-04`/`E-06` claimed `PASS`).

## Decisions

1. **Native ADK 2.17.1 Graph `Workflow` as `App.root_agent`:**
   - In `google-adk==2.17.1`, `Workflow` subclasses `BaseNode` (not `BaseAgent`) and cannot sit inside `LlmAgent.sub_agents` or `AgentTool`.
   - M004-R wraps the root `Workflow` in `App(name="ventureos_m004r", root_agent=workflow, resumability_config=ResumabilityConfig(is_resumable=True))` executed via `Runner`.
   - All deprecated template classes (`SequentialAgent`, `ParallelAgent`, `LoopAgent`) are eliminated across `ventureos/` (enforced by AST ban test `T-56`).

2. **Option A — Two-Wave Synchronized Peer Architecture:**
   - **Wave 1 (Concurrent Peers):** `wave1_research_team` (Tier 2 planner + active specialists from 7 Research specs) executes concurrently with `wave1_report_prep` (Tier 3 planner generating canonical structure and `[PENDING_EVIDENCE]` placeholders ONLY — zero factual claims pre-join).
   - **Barrier (`JoinNode` + `evidence_commit_verify`):** Waits for both branches and deterministically rejects pre-join factual claims, `self_certified_verified=True`, fabricated citations, or invalid passage bindings.
   - **Dynamic Routing (`Context.run_node()`):** `compliance_router` activates `regulatory_compliance_specialist` only when `regulated_data` is flagged. `targeted_remediation` re-runs only the responsible team (`research_team` vs `report_creation_team`).
   - **Wave 2 (`wave2_draft_edit` -> `freeze_artifact`):** Grounded Writer -> Editor -> `assert_fact_integrity` mutation lock -> immutable `save_artifact_idempotent()` returning SHA-256.
   - **Wave 3 (`wave3_critic_review`):** Read-only Critic inspects curated raw sources + frozen artifact by exact SHA-256 (never Writer summaries) and emits `PASS_RECOMMENDED | REVISE | BLOCKED | FOUNDER_DECISION_REQUIRED` (never `PASS`).
   - **Retry Cap:** Max 2 retries (3 total attempts -> `BLOCKED` / `CRITIC_FAIL_AFTER_2_RETRIES`).

3. **Dual-Persistence Authority Split:**
   - **SQLite `BlackboardDB` (authoritative governance record):** Hardened with `RLock`, `WAL`, `busy_timeout=5000`, `BEGIN IMMEDIATE`, append-only `events` triggers, optimistic concurrency (`expected_version`) on `save_manifest`, project-scoped `source_documents(project_id, id)`, `qa_verdicts.artifact_sha256`, plus `claims`, `assumptions`, `locked_facts`, `checkpoints`, and `budget_ledger`.
   - **ADK Session Service (`SqliteSessionService` / `DatabaseSessionService`):** Execution checkpoints, event replay, and HITL interrupt state only. Never authoritative for `PASS`, citations, or manifest scope.

4. **Deterministic Sole `PASS` Authority:**
   - `WorkflowEngine.evaluate_phase_gate(...)` is the sole authority permitted to persist `PHASE_GATE_DECIDED: PASS` and advance `projects.phase`.

5. **Native `mode='single_turn' | 'task'` & `finish_task`:**
   - Leaf specialists use ADK string literals `'single_turn'` or `'task'` with concrete Pydantic `output_schema` models (no dict/`Schema`, zero `'chat'` transfer loops).
   - Verified ADK 2.17.1 contract: `mode='task'` offers the `finish_task` tool (`FinishTaskTool`) rather than `response_schema`.

6. **Native HITL Pause/Resume:**
   - `hitl_founder_gate` emits ADK `RequestInput` (`founder_decision:{project_id}:{phase}`) without marking `PASS` or permanent `BLOCKED`; resuming records an actor-tagged `DecisionRecord` in `decisions`.

7. **Strict Runtime Isolation:**
   - `RuntimeMode.LOCAL_DETERMINISTIC` requires explicit caller-supplied `BaseLlm` (zero silent fallbacks).
   - `RuntimeMode.ADK_LOCAL_OLLAMA` probes local Ollama (`>=15s` cold-probe timeout) and fails closed if unreachable.
   - `RuntimeMode.ADK_CLOUD_GEMINI` unconditionally raises `PermissionError`.
   - `original_skill_snapshot/` remains 100% immutable (verified via full 58-file SHA-256 manifest).

## Consequences

- **Positive:** Eliminated every disconnected stub, synthetic production hook, deprecated template class, SQLite concurrency hazard, and unverified acceptance claim. Real end-to-end integration tests (`T-55..T-67`) caught 3 genuine cross-module defects (Windows CRLF SHA-256 normalization, invalid `QAStatus.REVISE` reference, and flat `SpecialistFinding` persistence) which were fixed and verified green.
- **Trade-off / Open:** Local `gemma4:12b` Ollama inference timed out in this host environment (no NVIDIA GPU detected; `nvidia-smi` unavailable). Offline deterministic ADK orchestration is fully verified; live local model throughput requires GPU acceleration or a smaller local model.
