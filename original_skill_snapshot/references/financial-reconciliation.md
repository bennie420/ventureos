# Financial Model Reconciliation Requirements (v2)

Apply before finalizing `04_Business_Plan.md`, `07_Market_and_Competition.md`, `08_Monetization_and_Financials.md`, `10_Pitch_Deck.md`, `11_Fundraising_and_Grants.md`, `15_Execution_Roadmap.md`, and `appendices/C_Financial_Assumptions.md`. Treat this as a blocking release gate if the model contains unresolved arithmetic errors or materially inconsistent assumptions. A model with unknown inputs may pass as an explicitly incomplete scenario, never as a validated forecast.

## v2 Agent & Blackboard Integration
- **Writer** populates formulas and scenario tables referencing `CIT-XXX` entries in `blackboard/citations.jsonl`.
- **Editor** enforces unit/currency/period consistency without mutating canonical numbers or formulas (`agents/editor.yaml` mutation lock).
- **Critic** gates Phase 4; any `FAIL/BLOCKED` verdict triggers up to 2 remediation retries, then routes to `99_Open_Items_Summary.md` via `scripts/build_open_items.py`.

## 1. Canonical input contract
Create a single assumption ledger with stable IDs and columns: input ID, name, value or range, unit, currency, period, segment, geography, scenario, source ID, evidence class, confidence, owner, last reviewed, and dependent outputs. Use one canonical definition for customer, active customer, paying account, seat, transaction, GMV, recognized revenue, cash receipts, CAC, ARPA/ARPU, churn, retention, gross margin, contribution margin, burn and runway. Explicitly distinguish stock measures (end-of-month customers, cash balance) from flow measures (new customers, revenue, cash movement). Do not mix monthly and annual values without conversion or combine gross transaction volume with net revenue.

## 2. Required calculations and identities
Use consistent time buckets (prefer monthly for first 36 months if credible inputs exist; otherwise provide symbolic model and scenario examples labeled ASSUMED). Show formulas, units and periods. Where relevant:
- Leads -> qualified prospects -> trials -> activated -> paying customers, with cohort conversion rates and attribution. Ensure each stage cannot exceed its predecessor absent separately identified inflows.
- `ending_customers_t = beginning_customers_t + new_customers_t - churned_customers_t` (adjust for reactivations and migrations explicitly); next period beginning = prior period ending.
- `recognized_revenue_t = sum(segment paying units_t * net realized price per unit_t) + separately defined usage/transaction/services revenue_t`, adjusting for discounts, refunds, deferred revenue, billing timing, and revenue recognition as applicable. Do not double count subscriptions and usage charges.
- `gross_profit_t = recognized_revenue_t - cost_of_revenue_t`; `gross_margin_t = gross_profit_t / recognized_revenue_t` if denominator > 0, else N/A.
- `operating_profit_t = gross_profit_t - operating_expenses_t` (state EBITDA or operating-income conventions, taxes, interest and depreciation treatment explicitly).
- `net_cash_flow_t = cash_receipts_t - cash_operating_payments_t - capex_t + financing_inflows_t - financing_outflows_t`; `ending_cash_t = beginning_cash_t + net_cash_flow_t`. Reconcile accrual revenue to cash receipts using payment terms and deferred revenue where material.
- `CAC = attributable acquisition spend / new paying customers` when denominator > 0; `LTV` requires a defensible gross-margin and churn/retention model, otherwise mark unknown. Do not assert LTV:CAC without compatible cohorts, units and definitions.
- `break_even` must name the criterion (operating profit, contribution margin or cash flow), time period, and threshold. `runway` is based on projected cash balances and burn, not profitability alone; if burn varies, calculate the first projected negative cash period rather than dividing by a single average.
- `funding_need = maximum cumulative projected cash deficit before target milestone + explicitly stated contingency - committed available financing`, with assumptions for timing, financing costs and minimum cash buffer. If no reliable forecast, provide a bounded conditional ask rather than an invented amount.

## 3. Scenario discipline and sensitivity
Create conservative, base and optimistic cases with a shared timeline, currency, accounting conventions and opening balance. Vary named drivers (e.g., lead volume, conversion, net price, churn, CAC, infrastructure cost, hiring, collection delay), not arbitrary top-line multipliers. Document driver correlations and constraints. Show scenario assumptions, revenue, gross profit, operating result, ending cash, runway and funding gap. Add one-way sensitivity for the 3-5 most material uncertain drivers; where possible calculate a two-way stress case (e.g., conversion down and CAC up). Clearly separate actuals, sourced benchmarks and hypothetical assumptions.

## 4. Market-to-revenue bridge
Reconcile SAM and SOM definitions to reachable buyer counts, geography, segments, addressable budgets and sales capacity. Show `reachable prospects -> acquired accounts -> active paying units -> revenue`, ensuring forecasted customers do not exceed reachable prospects without a stated expansion mechanism. Compare bottom-up obtainable share against SOM, and explain divergence from top-down TAM. Keep currency, pricing period and product units consistent.

## 5. Cross-file reconciliation table
In `appendices/C_Financial_Assumptions.md`, add a reconciliation table with: metric, canonical input/formula ID, period/scenario, canonical value, matching location in each dependent file, difference, tolerance, status (PASS / FAIL / UNKNOWN), correction or validation action. Reconcile at least: target segment, customer count, conversion, retention/churn, price, revenue, cost of revenue, gross margin, operating expense, cash burn, runway, funding request, use of funds, milestones, TAM/SAM/SOM denominator and pitch headline figures. A changed input must trigger recalculation and regeneration of every dependent file (plus a `DEC-XXX` log entry via `scripts/populate_decisions.py`).

## 6. Numerical acceptance tests
Run arithmetic checks with code or a spreadsheet engine when numeric data exists, not by visual inspection alone. Test:
1. Customer roll-forward and cohort totals.
2. Revenue buildup against units, prices, discounts and timing.
3. Gross profit and gross margin identities.
4. Cash roll-forward, financing, minimum cash and runway.
5. Scenario ordering and explanation of exceptions (optimistic need not have every metric larger).
6. Funding request versus cash shortfall, buffer and milestone use of funds.
7. Market funnel feasibility and pricing unit alignment.
8. Cross-document headline metric equality after normalization of units and periods.
Default arithmetic tolerance: absolute <= 0.01 currency unit for unrounded line items, or relative <= 0.1% for displayed rounded aggregates; use the larger tolerance only when the display explicitly rounds. Never use tolerance to excuse a structural mismatch or incompatible definitions. Mark nonnumeric unknowns as UNKNOWN, not PASS. Log test name, inputs, expected identity, actual difference, tolerance, result and resolution.

## 7. Release policy
- **FAIL/BLOCKED:** unresolved material discrepancy, broken formula, incompatible period/unit, hidden revenue double count, or unsupported factual forecast presented as verified.
- **CONDITIONAL:** arithmetic consistent but important inputs assumed or unknown; label outputs hypothetical and identify validation tests.
- **PASS:** arithmetic and cross-file reconciliation checks pass, with evidence status still disclosed. PASS is not proof of commercial feasibility, audit assurance, or accounting compliance.
- Add a Financial Reconciliation Status section to `08_Monetization_and_Financials.md` and appendix C. State checked period, scenarios, failed/unknown checks, and required human financial review. Require qualified accounting/tax review for external claims.
