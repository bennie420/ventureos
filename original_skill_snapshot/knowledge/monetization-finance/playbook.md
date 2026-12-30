# Domain Playbook — Monetization & Financial Modeling (`PB-FIN`)

**Domain ID:** `monetization-finance`
**Primary Deliverables:** `03_Business_Model.md`, `08_Monetization_and_Financials.md`, `appendices/C_Financial_Assumptions.md`, cross-checked against `04_Business_Plan.md`, `07_Market_and_Competition.md`, and `10_Pitch_Deck.md`.

## Decision-Tree Heuristics
- **`PB-FIN-01` (Stock vs. Flow Separation):** Never mix point-in-time stocks (cash balance, ending customers, seats) with period flows (new customers, revenue, burn). Label every metric's unit, currency, and time bucket.
- **`PB-FIN-02` (Pricing-Model Fit):** Evaluate at least seven applicable models (or document explicit exclusions). Tie the recommended billing unit directly to the buyer's perceived value metric and budget line item.
- **`PB-FIN-03` (Driver-Based Scenarios):** Build `conservative`, `base`, and `optimistic` cases by varying named drivers (leads, conversion, net price, churn, CAC, COGS, hiring)—never arbitrary top-line multipliers.
- **`PB-FIN-04` (Identity & Reconciliation Enforcement):** Verify customer roll-forward, revenue buildup, gross margin, operating profit, cash roll-forward, runway, and funding need identities per `references/financial-reconciliation.md`.
- **`PB-FIN-05` (Sensitivity & Stress):** Test 3–5 highest-impact uncertain drivers one-way, plus at least one combined downside case (e.g., lower conversion and higher CAC).
- **`PB-FIN-06` (Evidence Honesty):** Label every unverified price, conversion rate, CAC, churn, or market share input as `ASSUMED` or `UNKNOWN` and log it in `appendices/C_Financial_Assumptions.md` and `99_Open_Items_Summary.md`.
- **`PB-FIN-07` (Market-to-Revenue Bridge):** Confirm forecasted paying units never exceed reachable SAM/SOM prospects without a stated expansion mechanism.

## Anti-Hallucination Rules
- Do not assert `LTV:CAC` without compatible cohorts, gross margin, and churn definitions.
- Do not present hypothetical scenarios as validated forecasts.
