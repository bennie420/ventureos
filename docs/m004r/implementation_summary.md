# VentureOS M004-R — Implementation Summary

- **Branch:** `feat/m004r-adk2` (rollback baseline: `fc892f4` on `baseline/pre-m004r`)
- **Final Deterministic Verification:** `64 passed in 502.07s` (`51` baseline + `13` locked `T-55..T-67`), exit `0`, `-W error::DeprecationWarning`
- **AST Compliance:** `51` Python files scanned under `ventureos/`, `0` deprecated template class hits (`SequentialAgent`, `ParallelAgent`, `LoopAgent`), `0` `PYTEST_CURRENT_TEST` hits
- **Snapshot Immutability:** `original_skill_snapshot/` verified unchanged (`58` files, aggregate SHA-256 `eb187f1d56e1b0ec0d5b34529b0755598462668a28693c60bb0c530de9f3d9da`)

## Track-by-Track Delivered Changes

### 1. Blackboard & Schema Hardening (`blackboard-eng`)
- `ventureos/schemas/models.py`: Added canonical `EvidenceClassification` enum + `map_maturity_to_classification()` / `map_classification_to_maturity()` (never upgrades `FOUNDER_INPUT`/`SUPPORTED` to `VERIFIED`; never erases `CONFLICTED`). Added `ClaimRecord`, `AssumptionRecord`, `LockedFactRecord`, `CheckpointRecord`, `BudgetLedgerRecord`, `ManifestItem.phase`/`definition_version`, and `ScopeGateResult.artifact_sha256`.
- `ventureos/db/blackboard.py`: Thread-safe WAL SQLite (`check_same_thread=False`, `timeout=5.0`, `RLock`, `busy_timeout=5000`, `BEGIN IMMEDIATE`/`SAVEPOINT` `_write_tx`), `trg_events_no_update`/`trg_events_no_delete` append-only triggers, `ConcurrencyError` optimistic check on `save_manifest(expected_version=...)`, safe legacy migrations (`manifest_items` columns, `qa_verdicts.artifact_sha256`, `source_documents` PK `(project_id, id)`), new tables (`claims`, `assumptions`, `locked_facts`, `checkpoints`, `budget_ledger`), and complete reader/export APIs.
- `ventureos/teams/budget.py`: Added `RLock`, optional Blackboard persistence (`db`, `project_id`), idempotent replay handling, restart reload, and strict non-Critic reserve enforcement (`global_token_cap - reserved_critic_tokens`).

### 2. Research & Evidence (`research-eng`)
- `ventureos/teams/context_builder.py` (`DEF-01`): Truncation inside chunk payloads before wrapping (guarantees balanced `<UNTRUSTED_DATA>`/`</UNTRUSTED_DATA>` tags), instruction overflow error, embedded close-tag neutralization.
- `ventureos/qa/evidence_gate.py` (`DEF-05`): Re-exported canonical enum/mapping helpers from `schemas.models`; added `validate_evidence_package()` rejecting `self_certified_verified=True`, fabricated citations, and invalid bindings.
- `ventureos/ingestion/service.py` (`DEF-09`): Project-scoped deterministic `make_source_document_id()`; unextracted `.pdf` files honestly marked `EXTRACTION_REQUIRED` instead of filename-only classification.
- `ventureos/teams/provenance.py`: Added `source_sha256`/`citation_id`, `content_sha256()`, and `verify_citations_against_sources()`.
- `ventureos/teams/research_planner.py`: Defined 7 `RESEARCH_SPECIALISTS`, `select_specialists()`, budget charging in `consolidate()`, forced `self_certified_verified=False`, and `persist_evidence_package()`. Fixed flat `SpecialistFinding` persistence caught by `T-59`.
- `ventureos/agents/research.py`: Preserved `T-10`/`T-23`; blocked silent `VERIFIED` self-promotion; propagated `CONFLICTED` claims.

### 3. Document, Skills & Export (`doc-skills-eng`)
- `ventureos/experts/{models,registry,resolver,document_team}.py` (`DEF-02`, `DEF-06`): Added 8 `REPORT_SPECIALISTS` (tagged `OPTIONAL_VOS_010` where optional), strict `m.phase == phase` matching, removed hardcoded phase-skill lists.
- `ventureos/skills/registry.py` (`DEF-06`): Added `structured_markdown_authoring` authorized for `writer`; extended `activation_phases` through `phase_3`.
- `ventureos/skills/executor.py` (`DEF-10`): Removed fake `_default_handler` and `simulate_missing_output` production hook; fails closed with `BLOCKED`/`NO_SKILL_HANDLER_REGISTERED`.
- `ventureos/teams/document_planner.py`: Added Wave 1 `prepare_structure()` (`[PENDING_EVIDENCE]` placeholders only); replaced HTML-comment stub in `apply_remediation()` with real targeted remediation + SHA-256 version history.
- `ventureos/agents/{writer,editor}.py` & `ventureos/qa/fact_integrity.py`: Added grounded evidence binding, optional `date`/`status` protected fields, and `assert_fact_integrity()`.
- `ventureos/qa/packet_checker.py` (`DEF-11`): Added `validate_packet_supplemental()` wrapping untouched `original_skill_snapshot/scripts/check_packet.py`.
- `ventureos/export/packet.py` (`DEF-08`): Real `assumptions.jsonl` export, dynamic `runtime_mode`, `99_Open_Items_Summary.md`, `run_packet_checker()`, `package_packet_zip()`. Fixed Pydantic record handling for `list_citations()`/`list_decisions()`/`list_assumptions()`.

### 4. Judge & Governance (`judge-gov-eng`)
- `ventureos/teams/models.py`: Added `SpecialistFinding`, `CriticDefect`, `CriticVerdict`, `RemediationRoute`, `ExecutivePlan`, `ResearchWaveOutput`, `StructurePrepOutput`, `GroundedDraftOutput`, `PhaseGateDecision`.
- `ventureos/agents/executive.py`: Enforced planner-only delegation (`research_planner`, `report_planner`, `judge_orchestrator`).
- `ventureos/agents/critic.py`: Removed `inject_defects` production hook; enforced read-only guard & exact SHA-256 integrity.
- `ventureos/teams/critic_orchestrator.py`: Defined 6 `CRITIC_SPECIALISTS`, dynamic selection, independent context builder from frozen SHA-256 + raw sources, targeted `route_defects()` with 2-retry cap.
- `ventureos/teams/benchmark.py`: Labeled heuristic output honestly as `STRUCTURAL_HEURISTIC_ONLY_NOT_AI_QUALITY`.
- `ventureos/workflow/engine.py` (`DEF-03`, `DEF-04`): Removed `inject_critic_defects`, fixed JSON event parsing in `_has_phase_passed()`, routed Critic via `execute_authorized_skill()`, added sole authoritative `evaluate_phase_gate()`.

### 5. Native ADK 2.17.1 Orchestration (`adk-eng`)
- `ventureos/runtime_config.py`: `RuntimeMode`, `LocalOllamaConfig`, `check_ollama_reachable(timeout_s=15.0)`, fail-closed `build_model()`, thread-safe `UsageLogger`.
- `ventureos/adk_workflow.py`: 12-node + `JoinNode` + 24-edge native ADK 2.17.1 Two-Wave `Workflow` + `App(resumability_config=ResumabilityConfig(is_resumable=True))` + `SqliteSessionService`/`DatabaseSessionService`. Fixed Windows CRLF raw-byte loading (`p.read_bytes().decode(...)`) caught by `T-57..T-66` and `QAStatus.REVISE` -> `QAStatus.FAIL` caught by `T-61`/`T-64`.
- `ventureos/adk_pipeline.py`, `ventureos/agents/adk_bridge.py`, `ventureos/agent.py`, `ventureos/cli.py`: Retired legacy template pipeline & disabled bridge stub; wired real ADK 2.17.1 exports and `--runtime-mode` CLI flag.

### 6. Packaging, Quarantine, QA Harness & Docs (`qa-redteam`)
- `pyproject.toml` (`DEF-12`): Pinned installed dependencies + `[tool.pytest.ini_options] pythonpath = ["."]`.
- `m004_acceptance/SUPERSEDED_BY_M004R.md`: Quarantine notice preserving prior M004 evidence unmodified for audit history.
- `tests/helpers/scripted_llm.py`: Test-harness-only `BaseLlm` subclass with `capabilities`, `finish_task` support, `perf_counter` overlap timestamps, `ConcurrencyBarrier`, and strict `block_network_calls()` (patched `google.genai.Client.__init__` so type unions remain intact).
- `tests/test_milestone_002.py` (`T-05`, `T-08`), `tests/test_milestone_003.py` (`T-34`): Surgical migrations off removed synthetic hooks.
- `tests/test_milestone_004r.py`: Locked integration & red-team suite `T-55..T-67`.
- `evals/test_m004_live.py`: Rewritten as opt-in local Ollama `LOCAL-01..LOCAL-10` suite using real ADK `App`/`Runner` + `BlackboardDB` (`ADK_CLOUD_GEMINI` disabled).

## Defects Caught & Resolved During Stage 5 Integration Testing

1. **Windows CRLF SHA-256 mismatch (`ventureos/adk_workflow.py:407`):** `p.read_text()` normalized `\r\n` -> `\n`, mismatching raw-byte `doc.sha256` from `ingestion/service.py`. Fixed to `p.read_bytes().decode("utf-8", errors="replace")`.
2. **Invalid `QAStatus.REVISE` enum (`ventureos/adk_workflow.py:1417`):** `QAStatus` lacks `REVISE`, crashing `wave3_critic_review` on `REVISE` verdicts. Fixed to `QAStatus.FAIL` while preserving `critic_interface_status="ADK_CRITIC:REVISE"`.
3. **Flat `SpecialistFinding` claim drop (`ventureos/teams/research_planner.py:372`):** `persist_evidence_package()` skipped flat finding dicts with `claim_id` + `statement`. Fixed to persist flat findings cleanly (`claims=['CLM-001', 'CLM-002', 'CLM-003']` verified).
