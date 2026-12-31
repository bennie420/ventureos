# VentureOS Architecture Guide

> **Core design principle:** *LLMs orchestrate and reason; deterministic code enforces evidence, integrity, and phase acceptance.*

VentureOS separates **execution orchestration** (Google ADK 2.17.1 native `Workflow` graphs) from **domain governance** (deterministic Python services and registries) and **authoritative state** (a hardened, append-only SQLite Blackboard).

---

## 1. Layered System Architecture

```mermaid
flowchart TD
    subgraph Client["Entrypoints & Runtime Modes"]
        CLI["ventureos CLI (ventureos/cli.py)"]
        APP["ADK App Factory (ventureos/adk_workflow.py)"]
        CFG["RuntimeConfig (LOCAL_DETERMINISTIC | ADK_LOCAL_OLLAMA | ADK_CLOUD_GEMINI disabled)"]
    end

    subgraph Orchestration["Execution Layer — Native Google ADK 2.17.1"]
        WF["Workflow (BaseNode) + App(ResumabilityConfig)"]
        SESS["ADK Session Storage (SqliteSessionService / DatabaseSessionService)"]
        HITL["Native HITL (RequestInput interrupt/resume)"]
    end

    subgraph Governance["Domain Governance Layer — Deterministic Python"]
        ENG["WorkflowEngine (Sole Phase PASS Authority)"]
        REG["Document & Canonical Contract Registry"]
        EXP["Expert & Skill Registry + Fail-Closed SkillExecutor"]
        QA["QA Gates (scope_gate, evidence_gate, fact_integrity, packet_checker)"]
        PROV["Provenance Verifier (SHA-256 verbatim passage bindings)"]
        BUD["Thread-Safe BudgetLedger (Reserved Critic Pool)"]
    end

    subgraph State["Authoritative System of Record"]
        BB[("SQLite Blackboard (WAL + BEGIN IMMEDIATE + Append-Only Triggers)")]
        SNAP[("original_skill_snapshot/ (Versioned 58-file Baseline Contract)")]
    end

    CLI --> APP
    CFG --> APP
    APP --> WF
    WF <--> SESS
    WF <--> HITL
    WF --> ENG
    WF --> EXP
    WF --> QA
    WF --> PROV
    WF --> BUD
    ENG --> REG
    REG --> SNAP
    QA --> SNAP
    ENG <--> BB
    EXP <--> BB
    BUD <--> BB
    WF <--> BB
```

---

## 2. Two-Wave Synchronized Peer Workflow (Option A)

Naive parallel agent pipelines let writers draft before research exists. VentureOS enforces a **Two-Wave Synchronized Peer Architecture** inside a native ADK 2.17.1 `Workflow` (zero deprecated `SequentialAgent`, `ParallelAgent`, or `LoopAgent` classes):

```mermaid
flowchart TD
    S["startup_scope_gate (deterministic @node)"] --> EXEC["executive_director_node (Tier 1, mode=task, ExecutivePlan)"]
    EXEC --> R["wave1_research_team (Tier 2: 7 dynamic specialists)"]
    EXEC --> P["wave1_report_prep (Tier 3: headings + PENDING_EVIDENCE only)"]
    R --> J["join_wave1 (ADK JoinNode)"]
    P --> J
    J --> EV["evidence_commit_verify (deterministic Blackboard check)"]
    EV --> COMP["compliance_router (dynamic ctx.run_node if regulated_data)"]
    COMP --> W2["wave2_draft_edit (Writer -> Editor -> assert_fact_integrity)"]
    W2 --> FRZ["freeze_artifact (save_artifact_idempotent -> SHA-256)"]
    FRZ --> W3["wave3_critic_review (Tier 4: read-only, raw sources + frozen SHA-256)"]
    W3 -->|"REVISE (attempt < 3)"| REM["targeted_remediation (ctx.run_node on responsible team only)"]
    REM --> W2
    W3 -->|"REVISE exhausted (attempt == 3)"| BLK["blocked_terminal (CRITIC_FAIL_AFTER_2_RETRIES)"]
    W3 -->|"FOUNDER_DECISION_REQUIRED"| HITL["hitl_founder_gate (RequestInput -> DecisionRecord)"]
    HITL --> GATE["deterministic_phase_gate (WorkflowEngine.evaluate_phase_gate)"]
    W3 -->|"PASS_RECOMMENDED"| GATE
    GATE -->|"PASS"| DONE["PHASE_TRANSITION"]
    GATE -->|"Deterministic check failed"| BLK
```

### Key Architectural Choices

1. **Dual-persistence authority split:**
   - **SQLite Blackboard** (`ventureos/db/blackboard.py`) is the single source of truth for venture state, sources, classifications, manifests, citations, claims, assumptions, locked facts, budget charges, Critic verdicts, founder decisions, artifacts, and immutable events.
   - **ADK Session Storage** (`SqliteSessionService` / `DatabaseSessionService`) handles execution checkpoints and resumability only. Because ADK checkpointing is at-least-once, every Blackboard mutation enforces deterministic `idempotency_key` deduplication.
2. **ADK 2.17.1 constraint alignment:**
   - `Workflow` extends `BaseNode` (not `BaseAgent`), so it cannot sit inside `LlmAgent.sub_agents` or `AgentTool`. It runs as `App(root_agent=workflow, resumability_config=ResumabilityConfig(is_resumable=True))` via `Runner`.
   - `mode="task"` requires a concrete Python type / Pydantic `BaseModel` for `output_schema`.
   - `SqliteSessionService` is imported explicitly from `google.adk.sessions.sqlite_session_service` (not re-exported in `google.adk.sessions.__all__`).
3. **Separation of powers (4-tier hierarchy):**
   - **Tier 1 — Executive Director:** Delegates exclusively to team planners (`research_planner`, `report_planner`, `judge_orchestrator`). Hard-blocked from drafting prose or emitting `PASS`.
   - **Tier 2 — Research Team (7 dynamic specialists):** `market_researcher`, `competitive_analyst`, `technical_researcher`, `financial_researcher`, `regulatory_researcher`, `opposing_view`, `fact_checker`. Never self-certifies `VERIFIED`.
   - **Tier 3 — Report Creation Team (8 specialists):** `business_strategy_specialist`, `product_engineering_specialist`, `financial_specialist`, `legal_ip_specialist` (optional/domain-activated), `document_planner`, `writer`, `editor`, `internal_qa`. Wave 1 prep produces structure and `[PENDING_EVIDENCE]` slots only; Wave 2 drafts strictly from persisted Blackboard evidence and passes `fact_integrity` mutation locking.
   - **Tier 4 — Independent Judge/Critic Team (6 specialists):** `evidence_critic`, `technical_critic`, `financial_critic`, `legal_compliance_critic`, `cross_document_critic`, `canonical_contract_critic`. Reads raw curated sources + the exact frozen `artifact_sha256` (never Writer summaries). Can only emit `PASS_RECOMMENDED`, `REVISE`, `BLOCKED`, or `FOUNDER_DECISION_REQUIRED` — never phase `PASS`.
4. **Sole `PASS` authority:**
   `WorkflowEngine.evaluate_phase_gate()` is the only function authorized to record `PHASE_GATE_DECIDED: PASS` and advance `projects.phase`, verifying artifact existence/SHA-256, evidence checks, fact integrity, read-only Critic status, matching `artifact_sha256`, zero defects, and (for final packets) `packet_checker`.

---

## 3. SQLite Blackboard Schema Summary

Implemented in [`ventureos/db/blackboard.py`](../ventureos/db/blackboard.py) with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, `threading.RLock`, explicit `BEGIN IMMEDIATE` write transactions (nested `SAVEPOINT`), and append-only triggers blocking `UPDATE`/`DELETE` on `events`:

| Table | Purpose | Key Integrity Guarantee |
| :--- | :--- | :--- |
| `projects` | Venture metadata, active `phase`, `manifest_version` | Optimistic concurrency check on manifest writes |
| `source_documents` | Ingested files, raw-byte SHA-256, extraction status | Project-scoped PK `(project_id, id)`; `.pdf` flagged `EXTRACTION_REQUIRED` |
| `classifications` | Venture classification & founder risk-flag overrides | Timestamped history |
| `registry_definitions` / `canonical_artifacts` | Cached versioned registry & contract specs | Loaded from `original_skill_snapshot/` baseline |
| `manifest_items` | Per-project document scope & maturity tracking | Persists `phase` and `definition_version`; `expected_version` OCC |
| `citations` | Grounded citation records | Idempotent insert (`save_citation_if_new`) |
| `claims` | Classified evidence claims (`VERIFIED`/`FOUNDER_INPUT`/`ASSUMED`/`UNKNOWN`/`CONFLICTED`) | Canonical enum alignment; no silent upgrades |
| `assumptions` | Explicit venture assumptions exported to `assumptions.jsonl` | Real records only (no synthetic rows) |
| `locked_facts` | Immutable protected quantitative/date/citation facts | Rejects mutating existing `(project_id, fact_id, version)` hash |
| `decisions` | Actor-tagged founder decisions (incl. HITL resumes) | Auditable decision history |
| `qa_verdicts` | Deterministic & Critic review records | Cryptographically bound to `artifact_sha256` |
| `tasks` | Executed agent tasks & lineage | Idempotent PK `(project_id, idempotency_key)` |
| `artifacts` | Candidate & frozen Markdown deliverables | Immutable PK `(project_id, phase, artifact_path, sha256)` |
| `checkpoints` | Workflow node checkpoint records | Linked to ADK `session_id` / `invocation_id` |
| `budget_ledger` | Token, latency, model ID, cost accounting | Unique `(project_id, idempotency_key)`; `None` for unobserved tokens |
| `events` | Append-only audit log with SHA-256 `payload_hash` | SQLite triggers abort any `UPDATE` or `DELETE` |

---

## 4. `ventureos/` Package Map

```text
ventureos/
├── adk_workflow.py          # Native ADK 2.17.1 Two-Wave Workflow graph, HITL, App factory
├── runtime_config.py        # RuntimeMode (LOCAL_DETERMINISTIC / ADK_LOCAL_OLLAMA / disabled cloud), UsageLogger
├── cli.py                   # Local CLI entrypoint (`ventureos` console script)
├── agent.py                 # Exports real ADK 2.17.1 workflow factory (retired M001 placeholder)
├── adk_pipeline.py          # Backwards-compat shim re-exporting adk_workflow (0 deprecated imports)
├── db/
│   └── blackboard.py        # Thread-safe WAL SQLite Blackboard, migrations, triggers, idempotency
├── schemas/
│   └── models.py            # Canonical Pydantic records & EvidenceClassification <-> EvidenceMaturity mapping
├── registry/
│   ├── loader.py            # Loads versioned original_skill_snapshot/ baseline contracts
│   ├── evaluator.py         # Manifest instantiation & risk-flag reactivation rules
│   └── skill_validator.py   # Snapshot SHA-256 integrity validation
├── ingestion/
│   └── service.py           # Raw-byte SHA-256 ingestion, project-scoped IDs, honest PDF status
├── experts/
│   ├── models.py            # ExpertDefinition models
│   ├── registry.py          # Core experts + 8 dynamic REPORT_SPECIALISTS
│   ├── resolver.py          # Strict phase-matched expert/skill resolution
│   └── document_team.py     # Dynamic document execution plan builder
├── skills/
│   ├── models.py            # Skill contract models
│   ├── loader.py            # Skill YAML/contract loader
│   ├── registry.py          # Phase-scoped skill authorization matrix
│   └── executor.py          # Fail-closed SkillExecutor (explicit handler registration only)
├── agents/
│   ├── base.py              # AgentTask, AgentResult, HandoffRecord, GovernanceViolationError
│   ├── executive.py         # Tier 1 planner-only guardrails
│   ├── research.py          # T-10 anti-fabrication & FactCheckerAdapter
│   ├── writer.py            # Grounded evidence binding & no self-approval
│   ├── editor.py            # Mutation-lock enforcement
│   ├── critic.py            # Read-only SHA-256-bound Critic adapter
│   └── adk_bridge.py        # Thin bridge delegating to adk_workflow.py
├── teams/
│   ├── models.py            # Typed ADK mode="task" Pydantic contracts (ExecutivePlan, CriticVerdict, ...)
│   ├── research_planner.py  # 7 dynamic Research specialists + persist_evidence_package
│   ├── document_planner.py  # Wave 1 structure prep + real targeted remediation + version history
│   ├── critic_orchestrator.py # 6 specialist Critics + independent context + retry cap routing
│   ├── context_builder.py   # Tag-safe <UNTRUSTED_DATA> prompt-injection boundary
│   ├── provenance.py        # Exact offset + SHA-256 verbatim passage bindings
│   ├── budget.py            # Thread-safe, Blackboard-persisted BudgetLedger with Critic reserve
│   └── benchmark.py         # Structural heuristic scorer (explicitly labeled non-AI)
├── qa/
│   ├── scope_gate.py        # Mandatory canonical deliverable & exclusion-reason validation
│   ├── evidence_gate.py     # Evidence classification & anti-fabrication gate
│   ├── fact_integrity.py    # Protected-fact mutation lock validator
│   └── packet_checker.py    # Wraps baseline check_packet.py + supplemental contract checks
├── workflow/
│   └── engine.py            # Deterministic WorkflowEngine & sole evaluate_phase_gate() PASS authority
└── export/
    ├── __init__.py          # Package exports
    └── packet.py            # Real assumptions.jsonl, dynamic runtime_mode, Open Items, SHA-256 ZIP
```

---

## 5. Local GPU Inference Notes (Intel Arc A770 16 GB, Windows)

Cloud LLM calls are disabled by design (`ADK_CLOUD_GEMINI` unconditionally raises `PermissionError`). Verified local options on this Windows dual-GPU host (`AMD Radeon iGPU` + `Intel Arc A770 discrete`):

1. **Ollama (Vulkan) — Verified Working at `100% GPU`:**
   On dual AMD + Intel systems, AMD's switchable-graphics Vulkan layer hangs Ollama's Vulkan loader. Setting these two variables pins the discrete Arc A770:
   ```powershell
   $env:VK_LOADER_LAYERS_DISABLE="VK_LAYER_AMD_switchable_graphics"
   $env:GGML_VK_VISIBLE_DEVICES="1"
   $env:OLLAMA_HOST="127.0.0.1:11434"
   ollama serve
   ```
   Observed `100% GPU` decode speeds: `qwen2.5:3b` (`17.08 tok/s`, `50.3 s` cold load), `hermes3:8b` (`8.18 tok/s`, `124.7 s` cold load), `gemma4:12b` (`14.67 tok/s`, `249.9 s` cold load).
2. **`llama.cpp` SYCL (`b13842`, Windows) — Device Verified:**
   Standalone Windows SYCL build bundles `sycl9.dll`, `ggml-sycl.dll`, `mkl_sycl_blas.6.dll`, and Level Zero adapters (`no full oneAPI Base Toolkit install required`) and cleanly enumerates `SYCL0: Intel(R) Arc(TM) A770 Graphics (16258 MiB, 16248 MiB free)`. First-run Level Zero kernel warmup requires completing an initial shader-compile run before serving ADK requests via OpenAI-compatible `/v1`.
3. **Current Known Local-Model Trade-off:**
   ADK 2.17.1's `mode="task"` sends structured output through a `finish_task` tool call over `LiteLlm`/`ollama_chat`, which caused schema-compliance failures on `qwen2.5:3b` (`3/10` pass) and `hermes3:8b` (`2/10` pass), while `gemma4:12b` spent small token caps on hidden thinking tokens. Recommended follow-up: add a direct `OllamaNativeLlm(BaseLlm)` passing `think: false` + Ollama native JSON-schema `format`, and forward `VENTUREOS_OLLAMA_MODEL` inside `adk_workflow.py`.
