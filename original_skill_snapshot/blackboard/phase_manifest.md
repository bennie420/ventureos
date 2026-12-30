# Phase List, Task Breakdown & Deliverable Expectations (v2)

Every phase executes sequentially under `auto_continue: true`. Only a `BLOCKED` Critic verdict (after 2 retries), a missing required intake brief, or a financial reconciliation hard failure halts execution.

- **Phase 0: Intake & Research Foundation** (`executive` + `researcher` -> `critic`)
  - `appendices/A_Assumptions_and_Evidence.md` — **Evidence Ledger**
    - Goal: Map every material claim to its evidence class (`VERIFIED`, `SUPPORTED`, `INFERRED`, `ASSUMED`, `UNKNOWN`), source ID, confidence, business impact, and validation requirement.
  - `appendices/B_Research_Gaps.md` — **Research Gaps & Validation Tests**
    - Goal: Log every missing domain or external unknown, why it matters, decision affected, method, suitable source, and priority.
  - `appendices/E_Citation_Packet.md` (+ `blackboard/citations.jsonl`) — **Citation Packet**
    - Goal: Maintain exact claim-level provenance (`citation_id`, `claim_id`, `source_type`, `url_or_ref`, `retrieved_at`, `verification_status`, `exact_note`).
    - Must-haves: Public professional routes only; retrieval dates on volatile pricing, grants, and regulatory facts; zero fabricated URLs.

- **Phase 1: Executive & Validation** (`writer` -> `editor` -> `critic`)
  - `00_README.md` — **Packet Manifest & Navigation**
    - Goal: Serve as canonical index, reading order, project status, sources analyzed, unresolved questions, version history, and QA sign-off record.
  - `01_Executive_Brief.md` — **Executive Brief & Decision Dashboard**
    - Goal: One-sentence venture, problem/solution, buyer/user, why now, differentiation, business model, GTM thesis, funding strategy, 5 critical assumptions, 5 principal risks, next decision, and explicit verdict (`Proceed` / `Proceed with conditions` / `Validate before building` / `Reposition` / `Do not proceed in current form`).
    - Must-haves: Exact `# Founder Decision Dashboard` heading with all 8 readiness dimensions (Problem, Solution, Market, Monetization, Technical, GTM, Funding, Operational/Governance) + weighted Overall Readiness (0-100) and missing-evidence penalties.
  - `02_Opportunity_and_Validation.md` — **Opportunity & Experiment Design**
    - Goal: Problem severity/frequency, existing alternatives, urgency, willingness to pay, early adopters, JTBD, barriers, switching costs, and 10 riskiest assumptions.
    - Must-haves: Customer interview guide, survey outline, smoke test, landing page test, pricing test, and concierge/manual pilot — each with hypothesis, audience, method, metric, proposed success/failure thresholds, and resulting decision.

- **Phase 2: Business & Product** (`writer` -> `editor` -> `critic`)
  - `03_Business_Model.md` — **Business Model & Option Scoring**
    - Goal: Business Model Canvas, segmentation, buyer/user distinction, value exchange map, revenue/cost structure, defensibility, scalability, and unit economics.
    - Must-haves: At least 5 business-model options scored 1-10 across all 10 criteria (with scale direction defined for complexity, time, and capital) plus primary, secondary, first test, and initially avoid picks.
  - `04_Business_Plan.md` — **17-Section Business Plan**
    - Goal: Full operational plan covering concept through three-year outlook.
    - Must-haves: Mark external-circulation-safe sections vs. internal assumptions.
  - `05_Product_and_UX_Blueprint.md` — **Product & UX Blueprint**
    - Goal: Vision, personas, JTBD, journeys, service blueprint, IA, workflows, onboarding, accessibility, trust/safety, error/empty states, notifications, retention loops, support, analytics, and Must/Should/Could/Not-now MVP boundaries.

- **Phase 3: Build** (`writer` -> `editor` -> `critic`)
  - `06_Technical_Build_Packet.md` — **Technical Build Packet**
    - Goal: Implementation-neutral architecture, functional/NFRs, entities, API boundaries, authn/authz, integrations, hosting options, observability, backup/recovery, security/privacy, scalability, costs, deployment, testing, epics/stories/DoD, failure scenarios, tech debt register, and build/buy trade-offs.

- **Phase 4: Market, Revenue & Launch** (`writer` -> `editor` -> `critic`)
  - `07_Market_and_Competition.md` — **Market & Competition**
    - Goal: Market definition, TAM/SAM/SOM formulas (top-down & bottom-up where inputs exist), competitor matrix, positioning, white space, and capability comparison.
  - `08_Monetization_and_Financials.md` — **Monetization & Financial Scenarios**
    - Goal: At least 7 applicable monetization models (or explicit exclusions), packaging, free/paid boundary, billing unit, conservative/base/optimistic scenarios, formulas, COGS, margins, opex, cash needs, break-even, and `Financial Reconciliation Status`.
  - `appendices/C_Financial_Assumptions.md` — **Canonical Financial Ledger & Reconciliation**
    - Goal: Stable input IDs, stock-vs-flow definitions, cross-file reconciliation table, arithmetic test results (`PASS`/`FAIL`/`UNKNOWN`), tolerance rules, and remediation actions.
  - `09_Go_to_Market.md` — **Go-to-Market Strategy**
    - Goal: ICP, positioning, messaging, channel priority, launch stages (pre-validation -> repeatable growth), cost assumptions, measurements, success thresholds, and failure conditions.

- **Phase 5: Funding, Pitch & Relationships** (`writer` -> `editor` -> `critic`)
  - `10_Pitch_Deck.md` — **Pitch Deck Narrative & Investor Prep**
    - Goal: 12-15 slide narrative (title, single message, content, evidence needed, visual, presenter notes, unvalidated claims) + 15s/30s/2m/5m pitches + FAQ + 20 tough investor questions.
  - `11_Fundraising_and_Grants.md` — **Fundraising & Grants**
    - Goal: Assess bootstrapping through VC/hybrid paths, active verified grant programs (eligibility, official URL, deadlines), funding range, use of funds, runway, investor profile, data-room checklist, and diligence gaps.
  - `12_Partnership_and_Contact_Map.md` — **Partnership & Public Contact Map**
    - Goal: Tier 1/2/3 public organizations with category, fit, decision-maker title, public contact route, mutual value, collaboration, evidence, priority, confidence, and next action.
  - `13_Outreach_Materials.md` — **Outreach Templates & Scripts**
    - Goal: Pilot, partner, grant, investor, advisor, discovery, follow-up, and networking messages; meeting agenda, call scripts, and investor-call checklist with placeholders.

- **Phase 6: Governance & Execution** (`writer` -> `editor` -> `critic`)
  - `14_Risk_and_Compliance.md` — **Risk & Compliance Register**
    - Goal: Cover market, product, technical, security, privacy, AI, financial, operational, platform dependency, legal/regulatory, reputation, fraud/abuse, accessibility, and vendor risks with mitigations, contingencies, owners, and qualified-review gates.
  - `15_Execution_Roadmap.md` — **Execution Roadmap**
    - Goal: Dependency-first milestone sequence (immediate decisions -> growth), top 10 actions, top 5 not-yet, hiring/vendor priorities, operating cadence, weekly/monthly metrics, and stop/continue/pivot triggers.
  - `16_AI_Agent_Instructions.md` — **AI Agent Build Instructions**
    - Goal: Source-of-truth docs, MVP exclusions, architecture/security/privacy constraints, coding/testing standards, bounded work packages, prohibited actions, and mandatory human approval gates.
  - `appendices/D_Decision_Log.md` (+ `blackboard/decisions.jsonl`) — **Comprehensive Decisions Log**
    - Goal: Append-only log recording `DEC-ID`, date, phase, status (`LOCKED` / `PROVISIONAL` / `SUPERSEDED`), context, options considered/rejected, citation IDs, selected option, owner, reconciliation impact, and review trigger.

- **Phase 7: Reconciliation, QA & Terminal Summary** (`executive` + `critic`)
  - `scripts/check_packet.py` JSON Report — **Mechanical Acceptance Report**
    - Goal: Stage-aware structural validation, word-boundary coverage checks, and cross-file manifest/citation checks.
  - `99_Open_Items_Summary.md` — **Terminal Open Questions & Non-Finalized Decisions Sheet**
    - Goal: Consolidate all unresolved open questions (`Q-XXX`), all `PROVISIONAL` decisions from `decisions.jsonl`, all `UNKNOWN`/`UNVERIFIED` citations from `citations.jsonl`, and any `CONDITIONAL`/`BLOCKED` financial checks or Critic defects into one action-ready closing sheet.
