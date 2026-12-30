# VentureOS M004-R — Founder Review Checklist

> **Current Gate:** Ready for founder review. **Cloud Gemini calls remain DISABLED** and **M005 remains STOPPED** pending explicit sign-off below.

## M004-R Verification Summary

- [x] **64/64 deterministic tests PASS** (`51` M001–M004 baseline + `13` M004-R `T-55..T-67`), exit `0`, `-W error::DeprecationWarning`
- [x] **Zero deprecated ADK template classes** (`SequentialAgent`, `ParallelAgent`, `LoopAgent`) across 51 `ventureos/**/*.py` files
- [x] **Zero `PYTEST_CURRENT_TEST` short-circuits** and zero production synthetic hooks (`simulate_missing_output`, `inject_defects`, `inject_critic_defects`)
- [x] **`original_skill_snapshot/` immutability verified** (`58` files, aggregate SHA-256 `eb187f1d56e1b0ec0d5b34529b0755598462668a28693c60bb0c530de9f3d9da`)
- [x] **Prior misleading `m004_acceptance/` packet quarantined** via `SUPERSEDED_BY_M004R.md` (originals preserved unmodified)
- [x] **Local Ollama probe executed honestly** (`LOCAL-01` PASS, `LOCAL-10` PASS; `LOCAL-02..03` timed out on `gemma4:12b` without GPU acceleration; `LOCAL-04..09` blocked by timeout — zero cloud fallback)
- [ ] **Founder sign-off on local inference hardware / smaller model / cloud authorization (`OD-05`)**
- [ ] **Founder sign-off on `VOS-012`** (keep `packet_checker.py` supplemental wrapper vs versioned snapshot addendum)
- [ ] **Founder sign-off on `VOS-010`** (promote optional `REPORT_SPECIALISTS` to core or keep risk/domain-gated)
- [ ] **Founder authorization to merge `feat/m004r-adk2` and proceed beyond M004-R**

## Open Governance Decisions Carried Forward

- [ ] **OD-01 / Q1:** Confirm `original_skill_snapshot/` (v2) remains canonical immutable contract source.
- [ ] **OD-03 / Q2:** Confirm fixed canonical artifacts may never be deferred (default: **NO**).
- [ ] **OD-04:** Confirm jurisdiction-specific legal/IP counsel review policy per venture.
- [ ] **OD-05 / Q4 / Q5:** Decide model runtime strategy (GPU-enabled local Ollama vs smaller local model vs explicitly budgeted/approved cloud Gemini) and document-upload data policy.
- [ ] **VOS-009:** Promote hardened SQLite WAL `BlackboardDB` from `PROPOSED` to `ACCEPTED` for single-node runtime.
- [ ] **PDF Extractor Decision:** Select verified PDF text extractor or retain `EXTRACTION_REQUIRED` manual gate until next milestone.
