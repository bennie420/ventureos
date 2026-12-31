# Changelog

All notable changes to VentureOS are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- Engineering governance standards in [`CONTRIBUTING.md`](CONTRIBUTING.md): branch naming (`<type>/<scope>-<short-slug>`), Git worktree isolation (`.worktrees/`), Conventional Commits PR/merge format, SemVer release checklist, and auditable skill-baseline change policy.
- Pull request template in [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md) requiring scope, test evidence, changelog updates, skill-baseline impact, and zero-cloud attestation.
- `CHANGELOG.md` establishing auditable version history from `0.1.0-m001` through `0.4.0rc1`.

### Changed
- Clarified `original_skill_snapshot/` wording across `README.md`, `docs/ARCHITECTURE.md`, and `.github/workflows/ci.yml`: treated as a **versioned, auditable baseline / reference** (extensible via wrappers, and relocatable/amendable via dedicated PRs logged in `CHANGELOG.md` with updated SHA-256 manifests).
- Added `.worktrees/` to `.gitignore`.

---

## [0.4.0rc1] — 2026-12-30 (M004-R: ADK 2.0 Recovery & Local Runtime Integration)

> **Status:** Pending founder review and `main` branch promotion (`M005` stopped).
> **Commit lineage on `feat/m004r-adk2`:** `fc892f4` → `133cddb` → `a7fc5be` → `a776aea` → `2381e5e`.

### Added
- **Native Google ADK 2.17.1 Two-Wave Workflow (`ventureos/adk_workflow.py`):** Replaced deprecated template classes with native `Workflow`, `Edge`, `JoinNode`, `@node`, `Context.run_node`, `mode="single_turn" | "task"` Pydantic contracts, `App(resumability_config=ResumabilityConfig(is_resumable=True))`, SQLite session checkpointing (`SqliteSessionService`), and native `RequestInput` HITL interrupts.
- **Explicit runtime configuration (`ventureos/runtime_config.py`):** Added `LOCAL_DETERMINISTIC` (default), `ADK_LOCAL_OLLAMA` (local-only, fail-closed `LiteLlm`), and `ADK_CLOUD_GEMINI` (disabled, unconditionally raises `PermissionError`), plus thread-safe `UsageLogger` recording `None` when token counts are unobserved.
- **Hardened SQLite Blackboard (`ventureos/db/blackboard.py`):** WAL mode, `busy_timeout=5000`, `threading.RLock`, `BEGIN IMMEDIATE` write transactions (nested `SAVEPOINT`), append-only `events` triggers, optimistic manifest concurrency (`expected_version`), safe legacy migrations (`manifest_items.phase`/`definition_version`, project-scoped `source_documents`), and new tables (`claims`, `assumptions`, `locked_facts`, `checkpoints`, `budget_ledger`).
- **Hierarchical team contracts (`ventureos/teams/`, `ventureos/experts/`, `ventureos/skills/`):**
  - Tier 1 Executive planner-only delegation guardrails.
  - Tier 2 Research Team with 7 dynamic specialists, tag-safe `<UNTRUSTED_DATA>` context truncation, verbatim SHA-256 passage bindings, and `persist_evidence_package()`.
  - Tier 3 Report Creation Team with 8 dynamic specialists, Wave 1 structure prep (`[PENDING_EVIDENCE]` placeholders only), real targeted remediation with SHA-256 version history, and mutation-lock enforcement.
  - Tier 4 Independent Judge/Critic Team with 6 dynamic specialists reading raw curated sources + frozen `artifact_sha256` (max 3 attempts → `BLOCKED` with `CRITIC_FAIL_AFTER_2_RETRIES`).
- **Locked M004-R test suite & CI:** Added `tests/helpers/scripted_llm.py`, `tests/test_milestone_004r.py` (`T-55..T-67` → **`64/64` deterministic tests passing** under `-W error::DeprecationWarning`), root `pyproject.toml`, `.env.example`, `.github/workflows/ci.yml`, `README.md`, `docs/README.md`, `docs/ARCHITECTURE.md`, and complete `docs/m004r/` founder review packet + exported JSON/MD evidence.

### Fixed
- `DEF-01`: `context_builder.py` truncation slicing off closing `</UNTRUSTED_DATA>` tags.
- `DEF-02`: `manifest_items` dropping `phase`/`definition_version` and `resolver.py` wildcard phase matching.
- `DEF-03`: Fragile substring check for `PHASE_GATE_DECIDED` in `WorkflowEngine` replaced with `json.loads`.
- `DEF-04`: `run_phase()` hardcoding `qa_status="PASS"`; `WorkflowEngine.evaluate_phase_gate()` is now sole `PASS` authority.
- `DEF-05`: Aligned `EvidenceClassification` and `EvidenceMaturity` with explicit lossless mappings.
- `DEF-06`: Resolved `writer` skill authorization and dynamic Phase 0–3 skill activation.
- `DEF-07`: Made `BudgetLedger` thread-safe, Blackboard-persisted, and Critic-reserve protected.
- `DEF-08`: Exported real `assumptions.jsonl`, dynamic `runtime_mode`, `99_Open_Items_Summary.md`, and SHA-256 verified ZIP packaging (plus Pydantic `CitationRecord` serialization fix).
- `DEF-09`: Project-scoped `source_documents` IDs and honest `EXTRACTION_REQUIRED` status for unextracted PDFs.
- `DEF-10`: Removed `simulate_missing_output` production hook and fake `PASS` default from `SkillExecutor`.
- `DEF-11`: Wrapped upstream `original_skill_snapshot/scripts/check_packet.py` with supplemental VentureOS contract checks.
- `DEF-12`: Added root `pyproject.toml` enabling bare `pytest`.
- Stage 5 integration fixes: Windows CRLF raw-byte SHA-256 reading (`adk_workflow.py:407`), invalid `QAStatus.REVISE` → `QAStatus.FAIL` preserving `ADK_CRITIC:REVISE` (`adk_workflow.py:1417`), and flat `SpecialistFinding` persistence (`research_planner.py:372`).
- Synced `ventureos/__init__.py` (`__version__ = "0.4.0rc1"`) and added missing `ventureos/export/__init__.py`.

### Changed / Retired / Quarantined
- Retired deprecated `SequentialAgent`/`ParallelAgent`/`LoopAgent` from `ventureos/adk_pipeline.py` (re-export shim only).
- Replaced disabled `ventureos/agents/adk_bridge.py` stub and `ventureos/agent.py` placeholder with real `adk_workflow.py` exports.
- Quarantined prior contradictory M004 acceptance records in `m004_acceptance/SUPERSEDED_BY_M004R.md` (originals preserved).
- Removed `scratch_m003_packet/` and `scratch_m004_live/` from Git tracking and added to `.gitignore` (`a776aea`).

### Skill Baseline Tracking
- **`original_skill_snapshot/`:** `58` files verified unchanged against initial baseline aggregate SHA-256 `eb187f1d56e1b0ec0d5b34529b0755598462668a28693c60bb0c530de9f3d9da` (`docs/m004r/evidence/snapshot_integrity_report.json`).

### Known Limitations
- Local Ollama (`gemma4:12b`, `hermes3:8b`, `qwen2.5:3b`) verified running at `100% GPU` on Intel Arc A770 using `VK_LOADER_LAYERS_DISABLE=VK_LAYER_AMD_switchable_graphics` + `GGML_VK_VISIBLE_DEVICES=1`, but ADK `mode="task"` `finish_task` tool calling over `LiteLlm`/`ollama_chat` remains brittle (`qwen2.5:3b` `3/10`, `hermes3:8b` `2/10`, `gemma4:12b` thinking-token overhead).
- `adk_workflow.py` does not yet forward `VENTUREOS_OLLAMA_MODEL` into `LocalOllamaConfig`.
- `llama.cpp` SYCL (`b13842`) detects `SYCL0: Intel(R) Arc(TM) A770 Graphics` cleanly; one-time Level Zero kernel warmup pending.

---

## [0.1.0-m001..0.3.0-m003] — Pre-M004-R Baseline (`fc892f4`)

Initial commit capturing M001–M003 foundations (SQLite Blackboard, Master Document Registry, Canonical Artifact Contract, deterministic adapters, QA gates, packet export, 51-test baseline), prior standalone M004 prototype, and the 58-file `original_skill_snapshot/` reference baseline.
