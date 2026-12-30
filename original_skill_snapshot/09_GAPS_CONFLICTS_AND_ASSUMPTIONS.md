# Gaps, Conflicts and Assumptions
## Known gaps
- Original full skill package is not embedded in this ZIP; exact agent YAML, domain knowledge, complete document specifications and validator scripts must be supplied/imported.
- Earlier inspection of the skill listing showed a `check_packet.py` reference without that script appearing in the listed scripts directory. Verify against canonical package, do not assume it exists.
- Google ADK runtime/API versions, deployment choices, cloud-credit eligibility and service pricing have not been tested in this handoff.
- Exact regulatory requirements vary by venture and jurisdiction; no legal compliance conclusion is made.
- No actual research, interviews, paid pilot, financial projections or ADK execution tests have been performed by these specifications.

## Design tensions to resolve
1. Auto-continue phases versus founder approval: stop only at material/hard blockers and explicitly defined approval gates.
2. Dynamic trimming versus completeness: preserve excluded entries with reason and critic review.
3. Immutable master versus evolving requirements: version registry definitions; never mutate historical versions.
4. Critic independence versus shared LLM model: separate task context, read-only access and deterministic validators; model independence alone is insufficient.
5. Specialist Financial/Technical agents versus original four tiers: treat them as workers within existing governance.
6. Documentation PASS versus commercial validation: track separately.

## Assumptions
Python-based local-first prototype, SQLite, Markdown-first artifacts, Endcap XR test corpus, founder-controlled approvals. All subject to review.

## Required inputs before build
Canonical original skill archive; any prior Endcap XR decision logs; target Google Cloud project/budget constraints; chosen data retention policy; whether source files may be sent to cloud model APIs.
