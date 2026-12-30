# VentureOS M004-R — Security & Governance Report

## Enforced Controls & Verified Evidence

| Control | Implementation | Verification |
| :--- | :--- | :--- |
| **Zero Cloud Model Leakage** | `RuntimeMode.ADK_CLOUD_GEMINI` unconditionally raises `PermissionError` in `ventureos/runtime_config.py`. `ADK_LOCAL_OLLAMA` fails closed (`RuntimeError`) when unreachable — never falls back to cloud. | `T-55`, `LOCAL-01`, `block_network_calls()` across all `T-57..T-66` runs |
| **No Production Test Hooks / Env Short-Circuits** | Removed `simulate_missing_output` (`skills/executor.py`), `inject_defects` (`agents/critic.py`), and `inject_critic_defects` (`workflow/engine.py`). Zero `PYTEST_CURRENT_TEST` references in `ventureos/`. | AST/text scan across 51 `ventureos/**/*.py` files (`0` hits); migrated `T-08`, `T-34` |
| **Zero Deprecated Template Workflow Classes** | All legacy `SequentialAgent`, `ParallelAgent`, `LoopAgent` imports/references eliminated. | `T-56` AST scan (`51` files, `0` hits) + `-W error::DeprecationWarning` |
| **Prompt-Injection Boundary & Safe Truncation** | `build_role_context()` truncates inside chunk payloads reserving tag overhead, neutralizes embedded `</UNTRUSTED_DATA>` tokens, and raises `ValueError` if role instructions exceed budget. | `T-52`, `T-67` |
| **No Fabricated Citations or Self-Certification** | `ResearchPackage.self_certified_verified` forced `False`; `verify_citations_against_sources()` and `validate_evidence_package()` reject fabricated `CIT-999` IDs and SHA-256 mismatches; `UNKNOWN` claims preserved. | `T-10`, `T-32`, `T-35`, `T-53`, `T-59` |
| **Independent Read-Only Critic on Frozen SHA-256** | `wave3_critic_review` fetches frozen artifact directly from `BlackboardDB` by exact `artifact_sha256` and raw curated sources (never Writer summaries). Rejects `read_only_verified=False` or hash mismatch with `GovernanceViolationError`. | `T-54`, `T-60` |
| **Sole Authoritative Deterministic Phase Gate** | `WorkflowEngine.evaluate_phase_gate()` is the sole authority able to emit `PHASE_GATE_DECIDED: PASS` and advance `projects.phase`. Rejects missing artifact, mutated `ProtectedFact`, missing/stale SHA-256 verdict, spoofed raw Critic `"PASS"`, and failing evidence errors. | `T-07`, `T-28`, `T-29`, `T-36`, `T-46`, `T-62`, `LOCAL-10` |
| **Planner-Only Hierarchical Delegation** | `ExecutivePlan` and `ExecutiveAdapter` restrict delegation strictly to `research_planner`, `report_planner`, `judge_orchestrator`; block prose drafting and `PASS` emission. | `T-05`, `T-25`, `T-39`, `T-42`, `T-57` |
| **Append-Only Audit Trail & Concurrency Integrity** | SQLite `trg_events_no_update`/`trg_events_no_delete` triggers block audit tampering; `BEGIN IMMEDIATE`, `RLock`, `busy_timeout=5000`, and `expected_version` OCC protect parallel writes. | `T-06`, `T-14`, `T-58`, `T-65`, `blackboard-eng` multi-thread stress checks |
| **Budget Cap & Critic Reserve Protection** | Thread-safe `BudgetLedger` persisted atomically to SQLite `budget_ledger` prevents non-Critic teams from breaching `global_token_cap - reserved_critic_tokens`; idempotent replays cannot double-charge. | `T-50`, `T-51`, `T-67` |
| **Native HITL Interrupt & Founder Tagging** | `hitl_founder_gate` emits ADK `RequestInput` pause without setting `PASS` or permanent `BLOCKED`; resuming records actor-tagged `DecisionRecord` in `decisions`. | `T-66` |
| **Immutable Snapshot Integrity** | `original_skill_snapshot/` untouched across all 58 files (`SHA-256` aggregate digest identical). | `T-18`, `docs/m004r/evidence/snapshot_integrity_report.json` |
