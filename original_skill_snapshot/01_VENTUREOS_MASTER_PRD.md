# VentureOS Master Product Requirements Document
**Version:** 0.1 | **Status:** working draft | **Product:** private, reusable venture-development workstation.

## Problem and desired outcome
Founders have fragmented PRDs, research, decisions, financial assumptions and launch deliverables. Generic assistants can produce attractive files while skipping required research, role handoffs and QA. VentureOS must make execution traceable and enforceable, not merely generate prose.

## Users and boundaries
Primary user: founder/operator Chris Pahrman. First validation project: Endcap XR. Future venture types may include SaaS, marketplaces, AI products and nonprofits. Multi-tenant SaaS, billing, CRM automation, unattended external actions and polished UI are out of v0.1 scope.

## Functional requirements
- **PRD-01 Intake:** accept briefs, PRDs, PDFs, repos and structured notes; preserve source identity, hash, ingestion time and extraction errors.
- **PRD-02 Classification:** identify venture type(s), geography, stage and special risk flags; confidence and founder override required.
- **PRD-03 Registry:** instantiate a versioned project manifest from immutable master definitions; set REQUIRED/OPTIONAL/DEFERRED/NOT_APPLICABLE with reason and rule version.
- **PRD-04 Research:** derive specific research questions, provenance requirements and evidence gaps per selected deliverable.
- **PRD-05 Agent roles:** Executive orchestrates, Researcher gathers evidence, Writer drafts, Editor normalizes, Critic independently evaluates. Financial/Technical specialists are optional extensions subordinate to governance.
- **PRD-06 Workflow:** preserve original Phase 0-7 order, required artifacts, retry limits and hard blockers.
- **PRD-07 Blackboard:** persist facts, assumptions, decisions, citations, phase state, artifacts, tasks, QA verdicts and change history.
- **PRD-08 Integrity:** never invent research, customer traction, financial figures, citations, grants or tests. Classify VERIFIED/SUPPORTED/INFERRED/ASSUMED/UNKNOWN.
- **PRD-09 QA:** deterministic checks plus independent Critic; only workflow engine transitions phase to PASS.
- **PRD-10 Financials:** canonical inputs, linked scenarios, monthly/annual reconciliation, formula and cash checks; hard fail on inconsistency.
- **PRD-11 Export:** versioned Markdown plus optional PDF/DOCX/XLSX/ZIP, source index and open-item register; distinguish drafts from final.
- **PRD-12 Recovery:** resume after interruption without duplicating accepted tasks or losing decisions.
- **PRD-13 Founder review:** pause for irreversible actions, policy conflicts, unresolved critical decisions and material scope changes.

## Nonfunctional requirements
Auditability: every accepted claim links to a source or assumption. Reliability: idempotent tasks, atomic state updates and explicit failures. Security: least privilege, secret isolation, private storage, no external transmission without approval. Cost: per-run token/service usage log and budget threshold. Testability: deterministic fixtures and automated CI. Accessibility: readable exports and usable review interface.

## Success metrics
First proof: Endcap XR Phase 0 ingestion creates correct manifest, citations/gaps, independent Critic verdict, persisted state and reproducible restart. Full release: all Phase 0-7 artifacts and gates pass or are honestly BLOCKED, with no missing mandatory items disguised as complete.

## Non-goals and launch gate
No claim of venture commercial validation from document completion alone. No autonomous financial/legal advice or production deployment. Founder review is mandatory before scope expansion.
