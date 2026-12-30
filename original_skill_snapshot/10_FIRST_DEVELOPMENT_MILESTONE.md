# Milestone 001: Registry and Scope Gate
**Goal:** deterministic, restartable ingestion and venture-specific manifest generation. **No UI or cloud deployment.**

## Inputs
Original skill archive (must be obtained); Endcap XR PDFs; founder XR-first decisions; registry seed definitions.

## Build scope
- Validate skill references and report missing files.
- Hash and ingest files with provenance.
- Classify venture and record confidence/founder override.
- Instantiate full master registry into project manifest.
- Evaluate applicability with explanations and dependency checks.
- Persist Blackboard, manifest and event log.
- Run deterministic scope validation and independent Critic review.
- Emit Markdown scope report and open questions.

## Explicit exclusions
No full market research, no final venture packet, no financial forecasts, no cloud deployment, no billing, no polished frontend.

## Demo procedure
1. Start with clean local DB; import Endcap XR.
2. Confirm XR and retailer integration requirements active.
3. Confirm irrelevant manufacturing documentation N/A with reason.
4. Deliberately remove mandatory evidence requirement; verify FAIL.
5. Restore; verify scope QA PASS only if all tests pass.
6. Restart process; verify identical manifest version and history.
7. Add regulated-data flag; verify affected requirements activate and approvals invalidate.

## Exit criteria
T-01, T-02, T-03, T-04, T-09 and T-16 pass with logs and source hashes. Founder reviews manifest before authorizing Phase 0 research. Do not claim completion without test evidence.

## Antigravity first command (planning, not code)
Read all docs in this package and the canonical original skill. Produce a discrepancy report, proposed schemas and test fixtures for Milestone 001. Do not implement until founder approves the resolved source-of-truth baseline.
