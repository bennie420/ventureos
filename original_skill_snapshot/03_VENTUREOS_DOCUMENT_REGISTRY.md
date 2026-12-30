# Dynamic Document Registry Specification
**Architectural decision:** project manifest is an instantiated, versioned execution contract; master definitions are never deleted or mutated by a project.

## Two layers
**MasterDocumentRegistry:** canonical definitions and versions across all venture types. **ProjectDocumentManifest:** project-specific selections, research goals, assignments, status, evidence maturity and approvals.

## Required schema per definition
`document_id`, `title`, `category`, `phase`, `purpose`, `venture_types`, `risk_triggers`, `required_inputs`, `research_questions`, `required_evidence`, `dependencies`, `agent_roles`, `acceptance_tests`, `output_formats`, `approval_policy`, `registry_version`.

## Required schema per project item
`project_id`, `document_id`, `definition_version`, `applicability` (REQUIRED/OPTIONAL/DEFERRED/NOT_APPLICABLE), `reason`, `override_actor`, `status`, `evidence_maturity`, `owner_role`, `artifact_version`, `qa_verdict`, `last_updated`.

## Lifecycle
NOT_STARTED -> RESEARCHING -> READY_TO_DRAFT -> DRAFTING -> EDITING -> QA_REVIEW -> APPROVED -> FOUNDER_REVIEW -> FINALIZED. Side states: RESEARCH_BLOCKED, REVISION_REQUIRED, BLOCKED, NOT_APPLICABLE, DEFERRED. State transitions are workflow-authorized, not arbitrary agent edits. Evidence maturity remains separate.

## Applicability algorithm
1. Ingest and classify venture types, geography, stage and regulated/sensitive-data flags.
2. Instantiate all master definitions into candidate project manifest.
3. Apply deterministic applicability rules and risk triggers; preserve every exclusion with reason.
4. Produce required/optional/deferred/N-A lists and dependency graph.
5. Critic audits completeness, conflicts and unjustified exclusions.
6. Founder reviews material exclusions and ambiguity before Phase 0.
7. On new evidence, re-evaluate, version manifest, invalidate affected downstream approvals and log changes.

## Initial core document seed mapped to existing skill
Phase 0: Assumptions & Evidence; Research Gaps; Citation Packet.
Phase 1: README; Executive Brief; Opportunity & Validation.
Phase 2: Business Model; Business Plan; Product & UX Blueprint.
Phase 3: Technical Build Packet.
Phase 4: Market & Competition; Monetization & Financials; Go-to-Market; Financial Assumptions.
Phase 5: Pitch Deck; Fundraising & Grants; Partnership & Contact Map; Outreach Materials.
Phase 6: Risk & Compliance; Execution Roadmap; AI Agent Instructions; Decision Log.
Phase 7: Open Items Summary; QA report; ZIP package.
**Important:** exact document names and must-haves must be reconciled against the original skill package on import; this is a handoff seed, not a substitute for its manifest.

## Conditional modules (proposed)
SaaS: retention, support SLA, privacy/security, unit economics. AI: model evaluation, data provenance, human oversight. Marketplace: liquidity, trust, payments. Nonprofit: governance, impact measurement, funding eligibility. Hardware: manufacturing, certification, warranty. XR: device matrix, comfort, scale accuracy, performance. Regulated-data trigger: legal/compliance review.

## Example Endcap XR manifest selection
Core Phase 0-7: REQUIRED. XR device compatibility and spatial comfort: REQUIRED. Retail inventory/cart integration: REQUIRED. Apparel fit testing: DEFERRED pending pilot scope. Manufacturing: NOT_APPLICABLE unless physical hardware enters scope. Grant application: OPTIONAL unless funding strategy selects it. These are proposed classifications subject to founder scope review.

## Registry acceptance tests
No silent deletion; no N/A without reason; dependencies acyclic; no APPROVED without artifact and QA; no phase PASS with required BLOCKED item; reclassification invalidates stale approvals; reproducible manifest from same registry version and intake fixture.
