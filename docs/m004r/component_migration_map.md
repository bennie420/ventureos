# VentureOS M004-R — Component Migration Map

| Component / File | Pre-M004-R Status | Action | Post-M004-R Status |
| :--- | :--- | :--- | :--- |
| `ventureos/adk_pipeline.py` | Deprecated `SequentialAgent`/`ParallelAgent`/`LoopAgent`, disconnected | **RETIRED -> SHIM** | Re-exports `build_ventureos_app`, `build_ventureos_workflow`, `DEFAULT_APP_NAME`; 0 legacy imports |
| `ventureos/adk_workflow.py` | Did not exist | **NEW** | Native ADK 2.17.1 Two-Wave `Workflow` + `JoinNode` + `ctx.run_node()` + `RequestInput` HITL + `App(ResumabilityConfig)` |
| `ventureos/runtime_config.py` | Did not exist | **NEW** | `RuntimeMode`, `LocalOllamaConfig`, `check_ollama_reachable`, fail-closed `build_model`, `UsageLogger` |
| `ventureos/agents/adk_bridge.py` | Disabled stub raising `RuntimeError` | **RETIRED -> BRIDGE** | Thin `ADKWorkflowBridge` delegating directly to `ventureos.adk_workflow` |
| `ventureos/agent.py` | Static M001 `AGENT_TOPOLOGY` dict | **UPDATED** | Exports real ADK 2.17.1 workflow factory & runtime config |
| `ventureos/cli.py` | M001 commands only | **UPDATED** | Added `--runtime-mode` flag (fails closed on `ADK_CLOUD_GEMINI`) |
| `ventureos/db/blackboard.py` | Single sync conn, missing tables/triggers/OCC | **REFACTORED** | Thread-safe WAL + `RLock` + `BEGIN IMMEDIATE` + triggers + OCC + 5 new tables + complete readers |
| `ventureos/schemas/models.py` | Divergent `EvidenceMaturity` enum | **REFACTORED** | Unified `EvidenceClassification` + lossless mapping helpers + 5 new Blackboard record models |
| `ventureos/teams/budget.py` | In-memory, non-thread-safe | **REFACTORED** | `RLock`, Blackboard `budget_ledger` persistence, idempotency, restart reload, reserve protection |
| `ventureos/teams/context_builder.py` | `full[:max_chars]` sliced off closing tags | **REFACTORED** | Tag-safe chunk truncation + instruction overflow guard + spoof neutralization |
| `ventureos/teams/provenance.py` | Reusable binding check | **EXTENDED** | Added `source_sha256`, `citation_id`, `verify_citations_against_sources()` |
| `ventureos/teams/research_planner.py` | Budget uncharged; no DB persistence | **REFACTORED** | 7 `RESEARCH_SPECIALISTS`, `select_specialists()`, budget charge, `persist_evidence_package()` (flat + nested findings) |
| `ventureos/teams/document_planner.py` | Stub HTML-comment remediation | **REFACTORED** | 8 `REPORT_TEAM_SPECIALISTS`, Wave 1 `prepare_structure()`, real targeted `apply_remediation()` + SHA-256 history |
| `ventureos/teams/critic_orchestrator.py` | Deterministic substring check only | **REFACTORED** | 6 `CRITIC_SPECIALISTS`, dynamic selection, frozen-SHA-256 independent context, targeted `route_defects()` |
| `ventureos/teams/benchmark.py` | Unlabeled substring heuristic | **REFACTORED** | Explicitly labeled `STRUCTURAL_HEURISTIC_ONLY_NOT_AI_QUALITY` |
| `ventureos/teams/models.py` | Core team models only | **EXTENDED** | Added typed ADK `mode="task"` Pydantic `output_schema` contracts |
| `ventureos/agents/executive.py` | Could list leaf roles in tests | **REFACTORED** | Planner-only delegation (`research_planner`, `report_planner`, `judge_orchestrator`) |
| `ventureos/agents/critic.py` | Shipped `inject_defects` test hook | **REFACTORED** | Hook removed; read-only guard & SHA-256 bundle integrity enforced |
| `ventureos/agents/writer.py` | No grounded Blackboard binder | **EXTENDED** | Default `structured_markdown_authoring`; `bind_grounded_evidence()` & `render_grounded_draft()` |
| `ventureos/agents/editor.py` | Basic lock call | **EXTENDED** | `enforce_mutation_lock()`, rejects partial lock inputs |
| `ventureos/agents/research.py` | Reusable T-10/T-23 | **HARDENED** | Blocks silent `VERIFIED` promotion; propagates `CONFLICTED` & binding checks |
| `ventureos/experts/{models,registry,resolver,document_team}.py` | Writer mismatch; hardcoded phase list; loose phase filter | **REFACTORED** | `REPORT_SPECIALISTS`, strict `m.phase == phase`, dynamic resolution |
| `ventureos/skills/{registry,executor}.py` | Phase-0-only; fake `_default_handler` & `simulate_missing_output` | **REFACTORED** | `structured_markdown_authoring`, Phase 0–3 map, fail-closed `SkillExecutor` + `register_handler()` |
| `ventureos/qa/evidence_gate.py` | Orphaned; divergent enum | **REFACTORED** | Canonical enum re-export + `validate_evidence_package()` |
| `ventureos/qa/fact_integrity.py` | Missing `date`/`status` locks | **EXTENDED** | Optional `date`/`status` fields + `assert_fact_integrity()` |
| `ventureos/qa/packet_checker.py` | Orphaned; omitted 2 canonical files | **REFACTORED** | `validate_packet_supplemental()` wrapping untouched snapshot script |
| `ventureos/export/packet.py` | Empty `assumptions.jsonl`, hardcoded mode | **REFACTORED** | Real Pydantic-aware JSONL export, dynamic `runtime_mode`, `99_Open_Items_Summary.md`, ZIP SHA-256 |
| `ventureos/ingestion/service.py` | Global `SRC-001`; PDFs marked `INGESTED` | **REFACTORED** | Project-scoped deterministic IDs; PDFs honestly marked `EXTRACTION_REQUIRED` |
| `ventureos/workflow/engine.py` | `inject_critic_defects`; substring check; hardcoded `PASS` | **REFACTORED** | Hook removed, JSON event parse, authorized Critic, sole authoritative `evaluate_phase_gate()` |
| `pyproject.toml` | Missing | **NEW** | Pinned deps + `[tool.pytest.ini_options] pythonpath = ["."]` |
| `m004_acceptance/*` | Self-contradictory | **QUARANTINED** | Preserved untouched + `SUPERSEDED_BY_M004R.md` added |
| `evals/test_m004_live.py` | Raw `genai.Client` bypass | **REWRITTEN** | Opt-in local Ollama `LOCAL-01..LOCAL-10` via real ADK `App`/`Runner` + `BlackboardDB` |
| `tests/helpers/scripted_llm.py` | Did not exist | **NEW** | Test-harness-only `BaseLlm` with `finish_task`, `ConcurrencyBarrier`, network blocking |
| `tests/test_milestone_004r.py` | Did not exist | **NEW** | Locked integration & red-team tests `T-55..T-67` |
| `original_skill_snapshot/*` | Immutable contract (58 files) | **UNTOUCHED** | Verified identical SHA-256 aggregate digest (`eb187f1d...`) |
