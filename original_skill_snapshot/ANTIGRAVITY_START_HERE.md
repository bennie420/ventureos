# VentureOS v1.1: Antigravity Handoff

**Handoff state:** design and implementation planning ready; not a completed VentureOS application or founder-approved production deployment.

## Read these first
1. `VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json` (81 candidate definitions and exact canonical artifact contracts).
2. `CANONICAL_SKILL_ARTIFACT_CONTRACT.json` (25 fixed outputs, exact specification text).
3. `original_skill_snapshot/SKILL.md`, `blackboard/phase_manifest.md`, every `references/*.md`, agent YAML and knowledge playbooks.
4. `SKILL_CROSSWALK_v1.1.csv` and `OPEN_DECISIONS.md`.

## Binding distinctions
- **Original skill outputs are mandatory:** 17 numbered core files, five appendices, terminal summary, validator report, final ZIP. Dynamic registry can add conditional modules but must not remove these outputs without explicit founder-approved change to the source skill.
- The 81 catalog entries are research/document building blocks; they are not all standalone files required for every venture.
- Preserve Phase 0-7, four-tier roles, two-retry cap, citations/decisions append-only ledgers, Editor mutation lock, independent Critic, and strict mechanical QA.
- A generated legal/IP checklist is not proof of incorporation, assignment, registration or professional clearance.

## First Antigravity assignment
1. Run `python validate_handoff.py`.
2. Inspect the original skill snapshot, especially `scripts/check_packet.py`, and test its CLI help/phase options in a safe sandbox.
3. Propose Pydantic models for registry, manifest, citation, decision and gate state.
4. Produce a **requirements-to-tests traceability matrix** for Milestone 001 (ingestion, classification, scope selection, persistence, Critic scope gate).
5. Flag source conflicts; do not modify registry or skill silently.
6. Stop for founder review before implementation or cloud deployment.

## Initial development target
Local-first Google ADK learning prototype with deterministic registry engine and SQLite state; Endcap XR first test. Google Cloud deployment and actual costs remain unverified.
