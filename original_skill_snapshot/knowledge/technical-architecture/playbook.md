# Domain Playbook — Technical Architecture (`PB-TECH`)

**Domain ID:** `technical-architecture`
**Primary Deliverables:** `06_Technical_Build_Packet.md`, cross-checked against `05_Product_and_UX_Blueprint.md` (MVP boundary) and `14_Risk_and_Compliance.md` (security/privacy).

## Decision-Tree Heuristics
- **`PB-TECH-01` (Implementation Neutrality):** Define system boundaries, data entities, API contracts, and NFRs before selecting frameworks. If a stack choice lacks a locked `DEC-XXX`, compare at least two alternatives with trade-offs.
- **`PB-TECH-02` (Build vs. Buy):** Default to **Buy / Managed** for undifferentiated plumbing (auth, billing, email delivery, error tracking). Justify **Build** only when the component is core IP, cuts unit cost below a stated threshold, or addresses a hard compliance constraint.
- **`PB-TECH-03` (MVP Alignment):** Every epic, service, and integration in `06_Technical_Build_Packet.md` must trace to a `Must` item in `05_Product_and_UX_Blueprint.md`. Flag any `Should`/`Could` leakage as scope creep.
- **`PB-TECH-04` (Authn/Authz & Data Boundaries):** Specify authentication method, role/tenant isolation, secret storage, PII inventory, and least-privilege access for every data store and external API.
- **`PB-TECH-05` (Failure Modes & Recovery):** Document top failure scenarios (external API outage, rate limit, corrupted write, bad deploy), rollback path, backup cadence, and target RPO/RTO (marked `ASSUMED` if unvalidated).
- **`PB-TECH-06` (Observability & Cost Envelope):** Define structured logging, health checks, alert thresholds, and unit infrastructure cost drivers (per user/request/job) tied to Phase 4 COGS assumptions.
- **`PB-TECH-07` (AI / Automation Guardrails):** For AI-assisted workflows, specify human approval gates, fallback behavior on low confidence, eval/test harness, and prompt/data logging boundaries.

## Anti-Hallucination Rules
- Do not invent SLA guarantees, latency benchmarks, or cloud pricing; link vendor pricing to `CIT-XXX` with retrieval date or label `ASSUMED`.
- Never write production application code unless explicitly requested.
