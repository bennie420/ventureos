# Required Venture Launch Packet Documents (v2)

Generate all files below unless the user explicitly narrows scope. Use actionable tables, experiments, acceptance criteria, and traceable evidence rather than generic prose. Each file stands alone and links to the appropriate evidence, citation, and assumption appendices.

## Blackboard & Agent Ownership Note
- Drafted by **Writer** (`agents/writer.yaml`), polished under mutation lock by **Editor** (`agents/editor.yaml`), and gated by **Critic** (`agents/critic.yaml`) using `blackboard/phase_manifest.md`.
- Every factual claim links to `blackboard/citations.jsonl` (`CIT-XXX`) and every scope/model lock links to `blackboard/decisions.jsonl` (`DEC-XXX`).

## Phase 1: Executive and validation
### `00_README.md`
Packet purpose, manifest (including `appendices/E_Citation_Packet.md` and `99_Open_Items_Summary.md`), recommended reading order, project status, sources analyzed, major unresolved questions, update instructions, version history framework, and QA sign-off record.
### `01_Executive_Brief.md`
One-sentence venture, problem, solution, customer and buyer, why now, differentiation, business model, GTM thesis, funding strategy, stage, five critical assumptions, five principal risks, next decision, readiness score 0-100. Decision must be one of Proceed / Proceed with conditions / Validate before building / Reposition / Do not proceed in current form; justify with evidence.
Include the exact `# Founder Decision Dashboard` section with all eight readiness dimensions aligned to `references/phased-workflow.md` and `scripts/check_packet.py`:
- Overall Readiness
- Problem Readiness
- Solution Readiness
- Market Readiness
- Monetization Readiness
- Technical Readiness
- GTM Readiness
- Funding Readiness
- Operational/Governance Readiness
Include scoring rationale, weights, and missing-evidence penalties.
### `02_Opportunity_and_Validation.md`
Problem severity/frequency, existing behavior/alternatives, urgency, willingness to pay, early adopters, JTBD, timing, demand evidence, barriers, switching costs, status. Include problem statement, testable value proposition, ten riskiest assumptions, customer interview guide, survey outline, smoke test, landing page experiment, pricing test, concierge/manual pilot. For EACH experiment: hypothesis, audience, method, metric, success threshold, failure threshold, resulting decision. Thresholds must be explicitly proposed, not represented as validated benchmarks.

## Phase 2: Business and product
### `03_Business_Model.md`
Business Model Canvas, segmentation, buyer/user distinction, value exchange map, revenue streams, costs, resources, activities, partners, channels, defensibility, scalability, unit economics. At least five plausible business-model options. Score each 1-10 for customer value, revenue potential, adoption likelihood, gross-margin potential, scalability, defensibility, operational complexity, time to revenue, capital requirements, overall fit. Define direction of scales for complexity, time, capital and how total fit is derived. Recommend primary, secondary, first test, and initially avoid.
### `04_Business_Plan.md`
17 sections: executive overview; company/product concept; problem/opportunity; segments; market; competition; product; revenue model; marketing/sales; operations; team/hiring; technology; financial assumptions; funding; risks/mitigations; milestones; three-year outlook. Mark external-circulation-safe sections versus internal assumptions.
### `05_Product_and_UX_Blueprint.md`
Vision, principles, primary/secondary personas, JTBD, journeys, service blueprint, information architecture, workflows, onboarding, accessibility, trust/safety, error/empty states, notifications, retention loops, support. MVP, post-MVP, exclusions, dependencies, acceptance criteria, analytics events, north-star/activation/retention/guardrail metrics. Prioritize Must/Should/Could/Not now; keep MVP minimal.

## Phase 3: Build
### `06_Technical_Build_Packet.md`
Implementation-neutral system context, functional/nonfunctional requirements, recommended architecture, services/components, entities/relationships, API boundaries, authn/authz, integrations, hosting alternatives, observability, backup/recovery, security/privacy, scalability, costs, deployment, testing. Epics, stories, acceptance criteria, sequence, definition of done, tests, failure scenarios, technical debt register, build/buy. Compare unknown stack choices with trade-offs; do not write production code unless asked.

## Phase 4: Market, revenue, launch
### `07_Market_and_Competition.md`
Market definition, customer categories, TAM/SAM/SOM methodology and formulas, drivers/constraints, direct/indirect competitors, substitutes, entrants, positioning, white space. Cite inputs and show ranges, top-down/bottom-up where possible; otherwise leave symbolic formulas and validation gaps. Competitor matrix: customer, offer, pricing model, strengths, weaknesses, distribution, differentiation, threat. Capabilities: must match / must outperform / useful differentiators / not worth pursuing.
### `08_Monetization_and_Financials.md`
At least seven APPLICABLE models selected from subscription, usage, transaction, marketplace, enterprise, sponsorship, ads, services, data/analytics, grants, freemium, hybrid; if fewer than seven truly applicable, explain exclusions rather than force irrelevant models. For each: payer, value metric, price structure, illustrative price range explicitly assumed or sourced, revenue potential, sales difficulty, margins, friction, scalability, defensibility, risk, validation test. Recommend packaging, free/paid boundary, billing unit, term, discounts, pilots, enterprise terms, expansion, churn. Conservative/base/optimistic scenarios: price, customer count, conversion, retention, revenue, COGS, gross margin, opex, cash needs, break-even, formulas and assumptions. Include Financial Reconciliation Status and follow `financial-reconciliation.md`.
### `09_Go_to_Market.md`
ICP, early adopters, positioning, messaging, acquisition and channel priority, launch, content, community, sales, partnerships, referrals, activation, retention, success. Stages: pre-validation, private pilot, public beta, initial launch, repeatable growth. Each channel: audience, message, offer, cost assumption, measurement, success threshold, failure condition.

## Phase 5: Funding, pitch, relationships
### `10_Pitch_Deck.md`
12-15 slide narrative; include opening, problem, solution, product, why now, market, business model, traction/validation, competition, GTM, defensibility, financial outlook, team, funding ask, milestones. Per slide: title, single message, content, evidence needed, suggested visual, presenter notes, unvalidated claims. Also 15-second, 30-second, 2-minute and 5-minute pitches, investor FAQ, twenty difficult investor questions with candid answers. Narrative only, not a claim that slides were generated.
### `11_Fundraising_and_Grants.md`
Assess bootstrapping, customer-funded, grants, crowdfunding, accelerators, angels, VC, strategic, revenue-based, hybrid. For applicable paths: fit, readiness, advantages, costs/tradeoffs, evidence, timing, risks. With live research identify real active programs, eligibility, official application source, dates and fit; no guaranteed eligibility. Funding range, use of funds, unlocked milestones, runway assumptions, investor profile, data-room checklist, diligence gaps.
### `12_Partnership_and_Contact_Map.md`
Technology, distribution, integration, funding, research, associations, pilots, channels, strategic investors, advisors. For each recommended public organization: name, category, fit, division/program, decision-maker TITLE, public professional contact route, mutual value, specific collaboration, evidence, priority, confidence, next action. Tier 1 immediate / Tier 2 after validation / Tier 3 monitor. Never private contacts.
### `13_Outreach_Materials.md`
Pilot customer, partner, grant, investor, advisor, discovery, follow-up and professional networking messages; meeting agenda, discovery and partnership call scripts, investor-call checklist. Use placeholders for recipient-specific facts; no implied existing relationship.

## Phase 6: Governance and execution
### `14_Risk_and_Compliance.md`
Risk register for market, product, technical, security, privacy, AI, financial, operational, platform dependency, legal/regulatory, reputation, fraud/abuse, accessibility, vendors. Per risk: description, trigger, likelihood, severity, detectability, early indicator, mitigation, contingency, owner role, residual risk. Require qualified legal/tax/accounting/regulatory review.
### `15_Execution_Roadmap.md`
Milestone sequence: immediate decisions, validation, MVP, pilot, launch, growth. Each milestone: objective, deliverable, dependency, owner role, acceptance criteria, metric, risk, gate. Top ten actions, top five not yet, capability gaps, hiring/contractor priorities, vendors, operating cadence, weekly metrics, monthly strategy, stop/continue/pivot. Prefer dependencies to invented dates.
### `16_AI_Agent_Instructions.md`
Product objective, source-of-truth documents, MVP/exclusions, architecture/security/privacy constraints, coding/accessibility/testing/docs standards, branch/review workflow, done criteria, human approval gates, prohibited actions. Bounded work packages with goal, inputs, files/components, functional requirements, acceptance criteria, tests, dependencies, risks, required human review. No autonomous production deploy, service purchases, credential exposure, unauthorized data, stakeholder contact, binding legal/financial commitments or silent scope changes.

## Appendices
### `appendices/A_Assumptions_and_Evidence.md`
Evidence ledger: claim, VERIFIED/SUPPORTED/INFERRED/ASSUMED/UNKNOWN, source, confidence, impact, validation requirement.
### `appendices/B_Research_Gaps.md`
Missing information, why it matters, method, suitable source, decision affected, priority (`Q-XXX` IDs for `build_open_items.py`).
### `appendices/C_Financial_Assumptions.md`
Every financial input, formula, range, scenario, uncertainty, units and time period; ensure consistency with financial and market files. Include canonical assumption IDs, cross-file reconciliation table, arithmetic test results, PASS/FAIL/UNKNOWN status and remediation per `financial-reconciliation.md`.
### `appendices/D_Decision_Log.md`
Rendered from `blackboard/decisions.jsonl` via `scripts/populate_decisions.py`: decision, date, phase, status (`LOCKED` / `PROVISIONAL` / `SUPERSEDED`), context, options rejected, citations, owner, reconciliation impact, review trigger.
### `appendices/E_Citation_Packet.md`
Rendered from `blackboard/citations.jsonl` via `scripts/populate_citations.py`: `citation_id`, `claim_id`, `source_type`, `url_or_ref`, `retrieved_at`, `verification_status`, `exact_note`.

## Terminal Consolidation Artifact
### `99_Open_Items_Summary.md`
Generated last via `scripts/build_open_items.py` after QA/Critic gating. Consolidates all open `Q-XXX` questions, `PROVISIONAL` decisions, `UNKNOWN`/`ASSUMED`/`INFERRED` citations, and `CONDITIONAL`/`BLOCKED` financial checks or Critic defects.
