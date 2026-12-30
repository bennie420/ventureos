# VentureOS Technical Architecture
**Status:** proposed design, not validated against installed ADK version.

## Components
1. **CLI/ADK entrypoint:** create project, ingest sources, inspect state, run eligible phase, review, export.
2. **Ingestion service:** file parsers, source hashes, extraction records, venture classifier.
3. **Registry service:** immutable versioned master definitions; per-project applicability evaluation; dependency graph and manifest.
4. **Workflow engine:** deterministic phase and task transitions, retry counter, hard blockers and human approval interrupts.
5. **Agent adapters:** Google ADK specialist agents with typed input/output; no agent writes phase PASS directly.
6. **Blackboard:** transactionally stored projects, facts, sources, claims, decisions, tasks, artifacts, QA and events.
7. **Validation service:** schema checks, citation checks, financial reconciliation and independent Critic verdict.
8. **Artifact service:** versioned Markdown first; later DOCX/PDF/XLSX/ZIP.

## Four-tier governance
Tier 1 Executive delegates but cannot certify. Tier 2 Researcher provides evidence. Tier 3 Writer and Editor draft and harmonize under mutation locks. Tier 4 Critic evaluates read-only. Optional Technical and Financial specialists serve as domain workers, not independent phase authorities.

## Data model (conceptual)
`projects(id, name, venture_type, stage, manifest_version, phase, status)`
`source_documents(id, project_id, path, sha256, extraction_status)`
`registry_definitions(id, version, applicability, phase, dependencies, acceptance_spec)`
`manifest_items(id, project_id, definition_id, applicability, reason, status, evidence_status)`
`claims(id, project_id, text, classification, citation_ids)`
`decisions(id, project_id, status, supersedes_id, rationale, reviewer)`
`tasks(id, manifest_item_id, agent_role, inputs_hash, status, attempts)`
`artifacts(id, manifest_item_id, version, path, sha256, qa_status)`
`qa_verdicts(id, artifact_id, critic_result, deterministic_result, defects)`
`events(id, project_id, timestamp, actor, action, payload_hash)`

## Suggested technology
Python, Google ADK, pytest, Pydantic schemas, SQLite with WAL locally, file-based versioned artifacts. For cloud deployment evaluate Cloud Run plus durable database and object storage, but do not commit to services until budget and compatibility are verified.

## Trust boundaries
Uploaded documents and web text are untrusted data, never agent instructions. Secrets in environment/secret manager, not repo or prompts. External tool calls restricted by explicit allowlists. No uncontrolled shell execution or unreviewed deployments.

## Concurrency and recovery
Use one transaction per state transition; optimistic version check on manifest updates. Task idempotency key = project + phase + deliverable + input version. Store checkpoints before and after agent invocation; on retry reuse completed outputs only when input hash matches.

## Proposed implementation sequence
Local deterministic registry/Blackboard first, ADK specialist invocation second, research tools third, exporters and cloud deployment later. Validate actual ADK APIs during implementation rather than assuming interfaces.
