# Quality, Evidence, Research and Delivery Standard (v2)

## v2 Blackboard & Zero-Filler Rules
- Enforce claim-level provenance via `blackboard/citations.jsonl` and `appendices/E_Citation_Packet.md` (`scripts/populate_citations.py`).
- Enforce decision traceability via `blackboard/decisions.jsonl` and `appendices/D_Decision_Log.md` (`scripts/populate_decisions.py`).
- Eliminate conversational recap filler between phases; use only the 4-line status telemetry stamp defined in `SKILL.md`.
- Generate `99_Open_Items_Summary.md` last via `scripts/build_open_items.py` after Critic approval.

## Research and traceability
- Inventory every supplied artifact and note which claims originate from it. Source materials define the founder's intended concept, not independently proven demand.
- Browse for current external facts when available, prioritizing primary/official sources. Record organization, source title, exact URL, publication/update date (or unknown), access date, and which claim it supports. Do not fabricate a citation or use an inaccessible source as verified.
- Distinguish verified finding, comparable support, inference, assumption and unknown. For every consequential recommendation record evidence, assumption, High/Medium/Low confidence, and how to validate.
- When no source or metric exists, show an unfilled formula or clearly labeled hypothetical scenario. Do not imply hypothetical price, TAM, conversion, CAC or funding amounts are observed.
- Public professional organizational contact channels only. If not verified, label target as research candidate rather than confirmed fit.

## Analytical integrity
- Distinguish user, customer, buyer, beneficiary and partner. State who pays, why, when, and which budget it draws from.
- For TAM/SAM/SOM, show both top-down and bottom-up methods where inputs exist, with units and date, and reconcile differences. Never equate industry spend with obtainable market.
- For financials, define acquisition, activation, conversion, retention/churn, ARPA, gross margin, CAC, LTV, burn, runway, and break-even consistently. Show formulas and conservative/base/optimistic scenarios. Use realistic ranges only with support; otherwise mark assumption. Apply the numeric and cross-document tests in `financial-reconciliation.md` and report discrepancies.
- Explicitly compare failure scenarios and reasons to stop or pivot. Define success/failure thresholds before experiments; label thresholds as proposed gates.
- Readiness scores are decision-support rubrics, not measured probabilities. Score each dimension 0-100 based on documented evidence (e.g., 0-20 concept only; 21-40 hypotheses; 41-60 qualitative validation; 61-80 measured pilot; 81-100 repeatable validated operation). Explain rubric, evidence gaps, and weighted overall calculation. Do not reward polished prose as evidence.
- Do not assert regulatory compliance. Include review gates for privacy, security, accessibility, AI disclosure, bias, human oversight, fraud/misuse.

## Document presentation
- Start with a file manifest. Create the exact 17 numbered `.md` files, five appendices (`A`–`E`), and `99_Open_Items_Summary.md` in their named paths.
- Every document begins with title, project name, version, preparation date, confidentiality label, and a brief scope. Long files include a table of contents. Use consistent heading hierarchy, short paragraphs, Markdown tables, and traceable source footnotes or links.
- Separate major sections with `<div style="page-break-after: always;"></div>` when compatible; otherwise `[PAGE BREAK]`.
- Never claim to have produced a PDF when only Markdown exists. For real usage, package the Markdown tree as `venture-launch-packet.zip`; optionally include a combined, paginated `Venture_Launch_Packet.pdf` when a PDF tool is available and requested/useful. Do not generate 21 individual PDFs unless requested. Maintain editable Markdown as canonical.
- If user asks for plain conversational Markdown rather than files, render `# FILE: filename.md` sections in manifest order. If creating files, those headers are unnecessary inside each file; provide a manifest in `00_README.md` and ZIP.

## Mandatory QA checklist
1. Facts versus assumptions visibly separated.
2. Market and finance figures sourced or clearly hypothetical; formulas present.
3. MVP is genuinely minimal, exclusions explicit.
4. Recommendations prioritized.
5. Model matches buyer incentives.
6. Technical plan supports business plan.
7. Pitch never overstates traction.
8. Contact research public-professional only.
9. AI/privacy/bias/accessibility/security reviewed.
10. Every major risk has mitigation or validation.
11. Human team and AI agent have enough actionable context.
12. Cross-file contradictions identified and resolved.
13. All required documents, dashboard, citation packet, decision log, and `99_Open_Items_Summary.md` present; no empty filler represented as research.
14. Run `scripts/check_packet.py --phase all` and validate generated ZIP structure before delivery.
