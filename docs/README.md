# VentureOS Documentation

Start here to understand the architecture, review the M004-R recovery audit, and inspect exported verification artifacts.

## Core Guides
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — System design, Two-Wave ADK 2.0 graph, Blackboard schema, governance invariants, package map, and local GPU setup.
- [`../README.md`](../README.md) — Quickstart, repository layout, runtime modes, and verified test summary.

## M004-R Founder Review Package (`docs/m004r/`)
| Document | Purpose |
| :--- | :--- |
| [`architecture_decision_record.md`](m004r/architecture_decision_record.md) | Why prior M004 was replaced and the native ADK 2.0 decision record |
| [`implementation_summary.md`](m004r/implementation_summary.md) | Stage-by-stage summary of changes across M004-R |
| [`component_migration_map.md`](m004r/component_migration_map.md) | Reuse / refactor / retire / quarantine matrix for every module |
| [`test_results.md`](m004r/test_results.md) | Official `64/64` deterministic suite results (`T-01..T-67`) |
| [`local_model_evaluation.md`](m004r/local_model_evaluation.md) | Baseline Ollama `0.40.26` diagnostic probes and `LOCAL-01..LOCAL-10` report |
| [`security_and_governance_report.md`](m004r/security_and_governance_report.md) | Security boundaries, role authorization, and anti-fabrication guarantees |
| [`unresolved_defects.md`](m004r/unresolved_defects.md) | Honest register of remaining defects, open items, and follow-ups |
| [`founder_review_checklist.md`](m004r/founder_review_checklist.md) | Sign-off checklist (M005 remains stopped pending founder approval) |

## Exported Evidence (`docs/m004r/evidence/`)
- [`adk_execution_trace.json`](m004r/evidence/adk_execution_trace.json) — Real ADK `Runner` trace proving Wave 1 concurrent overlap
- [`blackboard_audit_export.json`](m004r/evidence/blackboard_audit_export.json) — Exported SQLite Blackboard tasks and append-only event log
- [`critic_defects_and_remediation.json`](m004r/evidence/critic_defects_and_remediation.json) — Independent Critic defects and SHA-256 remediation lineage
- [`endcap_xr_pilot_02_Opportunity_and_Validation.md`](m004r/evidence/endcap_xr_pilot_02_Opportunity_and_Validation.md) — Generated Endcap XR pilot artifact (deterministic ADK run)
- [`local_model_usage.json`](m004r/evidence/local_model_usage.json) — Recorded local model probe timings and honest usage tracking
- [`snapshot_integrity_report.json`](m004r/evidence/snapshot_integrity_report.json) — SHA-256 immutability proof for all `58` files in `original_skill_snapshot/`
