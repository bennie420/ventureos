# Shared Knowledge — Evidence Taxonomy & Anti-Slop Rules

## Evidence Classes
- **VERIFIED:** Directly confirmed by primary/official source, filing, live inspection, or deterministic code output with retrieval date.
- **SUPPORTED:** Corroborated by credible secondary/industry reporting or consistent adjacent evidence; not directly audited at the source.
- **INFERRED:** Derived logically from verified/supported inputs; must state the inference chain.
- **ASSUMED:** Explicit planning assumption used to unblock progress; must have an owner, impact note, and validation test.
- **UNKNOWN:** Material gap with no credible data yet; must include a `Q-XXX` entry in `appendices/B_Research_Gaps.md` and a proposed test.

## Anti-Slop Rules
- No fabricated URLs, benchmarks, TAM figures, grant eligibility claims, or private contact details.
- Never replace `[ASSUMED]` or `UNKNOWN` markers with confident-sounding prose.
- Use terse 4-line status telemetry stamps between phases; eliminate conversational filler.
