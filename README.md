# VentureOS

**A governed multi-agent venture-planning system built on native Google ADK 2.0 and an auditable SQLite Blackboard.**

> **Core idea:** *AI agents handle orchestration, research, drafting, and adversarial review — deterministic Python code enforces evidence provenance, mutation locks, budget caps, and phase acceptance.*

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Google ADK 2.17.1](https://img.shields.io/badge/google--adk-2.17.1-4285F4)
![Tests 64/64 Passing](https://img.shields.io/badge/deterministic%20tests-64%2F64%20passing-brightgreen)
![Cloud LLM Disabled](https://img.shields.io/badge/cloud%20LLM-disabled%20by%20design-critical)

---

## Why This Repo Exists

Most multi-agent prototypes let LLMs grade their own homework, pass raw prose between stages, and silently invent citations. VentureOS is engineered to solve the harder systems problem: **integrating native multi-agent workflows with hard, testable governance**.

- **Native Google ADK 2.17.1 graph execution** (`Workflow`, `Edge`, `JoinNode`, `ctx.run_node`, `mode="single_turn" | "task"`, `App(ResumabilityConfig)`, `SqliteSessionService`, `RequestInput` HITL) — **zero** deprecated `SequentialAgent`, `ParallelAgent`, or `LoopAgent` classes.
- **Two-Wave Synchronized Peer Architecture** — Research Team and Report Structure Prep run concurrently and synchronize at an ADK `JoinNode` *before* grounded drafting begins (preventing ungrounded claims).
- **Independent Judge/Critic Team** — reads raw curated sources and the exact frozen `artifact_sha256` (never writer summaries), routes targeted remediation back to the responsible planner, and enforces a strict 3-attempt cap (`initial + 2 retries -> BLOCKED`).
- **Authoritative SQLite Blackboard** — WAL mode, `BEGIN IMMEDIATE` transactions, thread-safe `RLock`, optimistic concurrency, append-only `events` triggers, idempotent writes, persisted `BudgetLedger`, and crash/restart recovery without duplicate rows or charges.
- **Zero-trust boundaries** — tag-safe `<UNTRUSTED_DATA>` prompt wrapping, fail-closed `SkillExecutor`, locked-fact mutation detection, auditable 58-file versioned skill baseline (`original_skill_snapshot/`), and **zero** cloud LLM calls without explicit authorization.

---

## Architecture at a Glance

```mermaid
flowchart TD
    S["startup_scope_gate"] --> E["Executive Director (Tier 1 · planner-only)"]
    E --> R["Wave 1: Research Team (7 specialists)"]
    E --> P["Wave 1: Report Structure Prep (headings + placeholders)"]
    R --> J["ADK JoinNode + Evidence Commit Check"]
    P --> J
    J --> C["Dynamic Compliance Router (ctx.run_node)"]
    C --> W["Wave 2: Grounded Writer -> Editor -> Fact-Integrity Lock"]
    W --> F["Freeze Candidate Artifact (SHA-256)"]
    F --> CR["Wave 3: Independent Critic Team (read-only, frozen SHA-256)"]
    CR -->|"REVISE (max 2 retries)"| RM["Targeted Remediation (responsible team only)"]
    RM --> W
    CR -->|"FOUNDER_DECISION_REQUIRED"| H["Native HITL (RequestInput -> DecisionRecord)"]
    H --> G["Deterministic Phase Gate (WorkflowEngine — sole PASS authority)"]
    CR -->|"PASS_RECOMMENDED"| G
    CR -->|"Retries exhausted"| B["BLOCKED (CRITIC_FAIL_AFTER_2_RETRIES)"]
```

For the full layered diagram, Blackboard schema table, ADK 2.17.1 constraint notes, and package map, see **[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)**.

---

## Repository Layout

| Path | Status | Purpose |
| :--- | :--- | :--- |
| **`ventureos/`** | Active | Core package: native ADK 2.17.1 workflow, Blackboard DB, registries, skills, QA gates, teams, CLI, export |
| **`tests/`** | Active | `64` deterministic offline tests (`T-01..T-67`) + test-only `helpers/scripted_llm.py` (`BaseLlm`) |
| **`evals/`** | Opt-in | Local Ollama evaluation harness (`LOCAL-01..LOCAL-10`) invoking real ADK `App`/`Runner` + Blackboard |
| **`docs/`** | Active | [`ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/README.md`](docs/README.md), and full [`docs/m004r/`](docs/m004r/) review packet + exported JSON/MD evidence |
| **`original_skill_snapshot/`** | Versioned Baseline | 58-file source-of-truth & reference skill contract (81 doc definitions, 25 canonical outputs, upstream `check_packet.py`); extended via adapters and auditable via `CHANGELOG.md` + SHA-256 manifest |
| **`m004_acceptance/`** | Superseded | Prior pre-recovery M004 acceptance archive, quarantined by [`SUPERSEDED_BY_M004R.md`](m004_acceptance/SUPERSEDED_BY_M004R.md) (preserved for audit history) |
| **`.github/workflows/`** | Active | Offline CI running snapshot integrity, AST governance scan, and `pytest` with `-W error::DeprecationWarning` |
| **`pyproject.toml`** | Active | Exact pinned dependencies, console script (`ventureos`), and pytest config |
| **`.env.example`** | Active | Safe template for local Ollama and Intel Arc A770 Vulkan settings (no secrets) |

---

## Quickstart

### 1. Install (Python 3.12+)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### 2. Run the Offline Deterministic Suite (`64/64`, Zero LLM / Network Calls)
```powershell
pytest tests -v --tb=short -W error::DeprecationWarning
```
*(Tip: if global pytest plugins like `logfire`/`playwright`/`Faker` slow startup on Windows, append `-p no:logfire -p no:playwright -p no:Faker`.)*

### 3. Use the Local CLI
```powershell
ventureos --db local.db init-project my-venture "My Venture"
ventureos --db local.db ingest my-venture path/to/notes.md
ventureos --db local.db classify my-venture
ventureos --db local.db build-manifest my-venture
ventureos --db local.db validate-scope my-venture --report scope_report.md
ventureos --db local.db status my-venture
```

### 4. Opt-In Local Ollama Evaluation (No Cloud Calls)
```powershell
$env:PYTHONUTF8="1"
$env:OLLAMA_API_BASE="http://127.0.0.1:11434"
$env:VENTUREOS_ENABLE_LOCAL_OLLAMA="1"
$env:VENTUREOS_OLLAMA_MODEL="ollama_chat/qwen2.5:3b"  # or gemma4:12b / hermes3:8b
pytest evals/test_m004_live.py -v --tb=short
```
See [`.env.example`](.env.example) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#5-local-gpu-inference-notes-intel-arc-a770-16-gb-windows) if you are running on a Windows dual-GPU host (`AMD iGPU` + `Intel Arc A770`).

---

## Runtime Modes & Safety Guarantees

| Mode | Behavior | Cloud Calls | Default |
| :--- | :--- | :--- | :--- |
| `LOCAL_DETERMINISTIC` | Executes real ADK 2.17.1 `Workflow` + `BlackboardDB` with caller-supplied `BaseLlm` (`tests/helpers/scripted_llm.py` in tests); zero network access | Prohibited | **Yes** |
| `ADK_LOCAL_OLLAMA` | Routes through `LiteLlm` to local Ollama (`127.0.0.1:11434`) only; fails closed if unreachable — never falls back to cloud | Prohibited | Opt-in |
| `ADK_CLOUD_GEMINI` | Defined for explicit future authorization; **unconditionally raises `PermissionError`** | Disabled | Blocked |

---

## Verified Status & Honest Evaluation

We strictly separate **engineering integration proof** from **local model quality** and **cloud evaluations**:

| Track | Result | Evidence |
| :--- | :--- | :--- |
| **Deterministic regression & integration (`T-01..T-67`)** | **`64/64 PASS`** (`0` failed, `0` skipped, `0` warnings under `-W error::DeprecationWarning`) | [`docs/m004r/test_results.md`](docs/m004r/test_results.md) |
| **Static governance & AST scan** | **`0`** deprecated template classes (`SequentialAgent`/`ParallelAgent`/`LoopAgent`), **`0`** `PYTEST_CURRENT_TEST` hits | `.github/workflows/ci.yml` + `T-56` |
| **Versioned skill baseline** | **`58/58`** files match recorded manifest (SHA-256 `eb187f1d...3d9da`; changes require `CHANGELOG.md` + manifest update) | [`snapshot_integrity_report.json`](docs/m004r/evidence/snapshot_integrity_report.json) |
| **Local GPU evals (`LOCAL-01..LOCAL-10`, Intel Arc A770)** | Vulkan GPU fix verified (`100% GPU`): `qwen2.5:3b` `3/10` (`17.08 tok/s`), `hermes3:8b` `2/10` (`8.18 tok/s`), `gemma4:12b` loaded at `14.67 tok/s` (thinking tokens + `finish_task` schema drift under `LiteLlm`) | [`docs/m004r/local_model_evaluation.md`](docs/m004r/local_model_evaluation.md) |
| **Cloud Gemini evals** | **Not executed / disabled** pending explicit founder authorization | `ADK_CLOUD_GEMINI` guard |

### Key Engineering Lessons & Next Improvements
1. **Why naive local `mode="task"` failed:** ADK 2.17.1's `mode="task"` wraps structured output inside a `finish_task` tool call over `LiteLlm`/`ollama_chat`, which smaller/older local models often mangle. A direct `OllamaNativeLlm(BaseLlm)` passing `think: false` + native JSON-schema `format` is the cleanest next step.
2. **Real bugs caught by integration testing (not mocks):** Windows CRLF normalization breaking raw-byte SHA-256 binding, an invalid `QAStatus.REVISE` reference on remediation paths, flat `SpecialistFinding` records dropped by `persist_evidence_package()`, and `CitationRecord` Pydantic-vs-dict handling in packet export.
3. **Environment config gap noted honestly:** `adk_workflow.py` currently builds the default `LocalOllamaConfig` without reading `VENTUREOS_OLLAMA_MODEL` — tracked in follow-up work.

---

## Documentation Index

- **[`CONTRIBUTING.md`](CONTRIBUTING.md)** — Branch naming, Git worktrees, Conventional Commit PR/merge format, SemVer rules, and auditable skill-baseline policy
- **[`CHANGELOG.md`](CHANGELOG.md)** — Versioned history from `0.1.0-m001` through `0.4.0rc1`
- **[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)** — Full architecture, sequence flow, Blackboard schema, package map, and Arc A770 GPU notes
- **[`docs/README.md`](docs/README.md)** — Complete index of M004-R reports and exported evidence artifacts
- **[`docs/m004r/architecture_decision_record.md`](docs/m004r/architecture_decision_record.md)** — M004-R recovery ADR
- **[`docs/m004r/security_and_governance_report.md`](docs/m004r/security_and_governance_report.md)** — Security & governance verification
- **[`docs/m004r/unresolved_defects.md`](docs/m004r/unresolved_defects.md)** — Honest open items & defects register
- **[`docs/m004r/founder_review_checklist.md`](docs/m004r/founder_review_checklist.md)** — Sign-off checklist (M005 stopped pending approval)
