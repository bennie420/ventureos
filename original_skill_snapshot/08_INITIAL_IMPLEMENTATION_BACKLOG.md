# Initial Implementation Backlog
**Priority P0 = must before Phase 0 proof; P1 = before full packet; P2 = later.** Estimates are rough task-sizing, not commitments.

| ID | Priority | Task | Done when |
|---|---|---|---|
| B-01 | P0 | Import canonical skill package, inventory files | All references resolved or blocked |
| B-02 | P0 | Pydantic registry and manifest schemas | Validation tests pass |
| B-03 | P0 | SQLite Blackboard and migration | Restart test passes |
| B-04 | P0 | Source ingestion and hashing | Provenance test passes |
| B-05 | P0 | Venture classification with override | Endcap fixture reviewed |
| B-06 | P0 | Applicability/dependency evaluator | N/A reason and cycle tests pass |
| B-07 | P0 | Scope Critic/validator | Invalid exclusion rejected |
| B-08 | P0 | Phase 0 task engine | No skip; retry and blockers logged |
| B-09 | P0 | ADK Executive/Researcher/Critic adapters | Typed handoff trace captured |
| B-10 | P1 | Writer/Editor and mutation locks | Locked fact change rejected |
| B-11 | P1 | Citation/provenance checks | Unsupported claim flagged |
| B-12 | P1 | Phase 1-7 workflows | Phase gate suite passes |
| B-13 | P1 | Financial model and reconciliation | Balance mismatch hard fails |
| B-14 | P1 | Artifact exporters and ZIP | Completeness validation passes |
| B-15 | P1 | Audit and change impact invalidation | Reclassification test passes |
| B-16 | P2 | Cloud deployment and monitoring | Budget/security/recovery approved |
| B-17 | P2 | Private UI | Founder can review manifest and approvals |

## Work sequencing
First build B-01 through B-07 without LLM dependence; then B-08/B-09 and a single Phase 0 slice. Defer full UI and cloud until local reliability proven.
