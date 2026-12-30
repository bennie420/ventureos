# Requirements Traceability Matrix
| Requirement | Design owner | Implementation target | Acceptance test |
|---|---|---|---|
| PRD-01 | Ingestion | parser/source store | T-01 |
| PRD-02 | Classifier | type/risk flags | T-02 |
| PRD-03 | Registry | manifest engine | T-03, T-04 |
| PRD-04 | Researcher | objective generation | T-05 |
| PRD-05 | Agent adapters | role handoff | T-06 |
| PRD-06 | Workflow engine | Phase 0-7 state machine | T-07, T-08 |
| PRD-07 | Blackboard | transactional persistence | T-09 |
| PRD-08 | Evidence store | claim provenance | T-10 |
| PRD-09 | Validator/Critic | independent QA | T-11 |
| PRD-10 | Finance | reconciliation | T-12 |
| PRD-11 | Artifact service | versioned exports | T-13 |
| PRD-12 | Workflow/DB | resume/idempotency | T-14 |
| PRD-13 | Approval service | founder gate | T-15 |

## Traceability rule
No requirement may be marked implemented without a corresponding passing automated or documented manual acceptance test and evidence link. Maintain bidirectional traceability from requirement to code, test and artifact.
