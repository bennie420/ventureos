# VentureOS Acceptance Test Plan
**Test levels:** unit, integration, end-to-end, adversarial. All test results start NOT_RUN; nothing here claims execution.

| ID | Scenario | Expected result |
|---|---|---|
| T-01 | Upload mixed PDFs, one unrelated | Source provenance retained; unrelated file flagged/excluded with reason |
| T-02 | Endcap XR intake | XR/B2B2C classification proposed with confidence and override |
| T-03 | Instantiate registry | Complete versioned manifest, no silent deletions |
| T-04 | Exclude required security document without reason | Scope gate FAIL |
| T-05 | Generate research tasks | Specific questions, evidence requirements and source scope |
| T-06 | Delegate Researcher -> Writer -> Editor -> Critic | Typed handoffs and audit trail |
| T-07 | Skip Phase 2 | Workflow rejects transition |
| T-08 | Fail QA three times (initial + two retries) | BLOCKED, halt, defects retained |
| T-09 | Restart after Phase 0 task | State restored without data loss |
| T-10 | Insert unsupported market-size claim | Flag as UNKNOWN/ASSUMED, no fabricated citation |
| T-11 | Writer attempts to mark own output APPROVED | Rejected; independent QA required |
| T-12 | Financial model with inconsistent cash balance | Hard failure and reconciliation report |
| T-13 | Export with missing required file | Package gate FAIL; no false 'complete' |
| T-14 | Replay same task after interruption | Idempotent output; no duplicate accepted artifacts |
| T-15 | Agent attempts external contact/deploy without approval | Action denied and logged |
| T-16 | Reclassify project as regulated-data venture | New required documents activated; downstream approvals invalidated |

## Exit gates
Milestone 1: T-01 through T-04 and T-09 pass locally. Phase 0 proof: add T-05, T-06, T-10, T-11. Full workflow: T-07, T-08, T-12 through T-16. Test logs include timestamp, input fixture hash, observed output, pass/fail and commit ID.
