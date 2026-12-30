"""Real Google ADK Hierarchical & Parallel Multi-Agent Pipeline for VentureOS.

Uses actual Google ADK orchestration primitives:
- ParallelAgent: Research Team and Report Creation Team execute concurrently.
- LoopAgent (max_iterations=3): bounded remediation (initial + 2 retries).
- Agent (LlmAgent): Executive Director, Research Team, Report Creation Team,
  and Independent Judge/Critic Team reading/writing shared ADK session state.

No mocks. No hardcoded API keys. Requires GEMINI_API_KEY in environment to run.
"""

from __future__ import annotations

import os
from typing import Optional

from google.adk.agents import Agent, LoopAgent, ParallelAgent, SequentialAgent

DEFAULT_MODEL = os.environ.get("VENTUREOS_MODEL", "gemini-3.5-flash-lite")


def build_ventureos_adk_pipeline(model: Optional[str] = None) -> SequentialAgent:
    """Build the real Google ADK VentureOS multi-agent orchestration tree."""
    model_id = model or DEFAULT_MODEL

    # Tier 1: Executive Director (decomposes outcome & sets phase objective)
    executive_director = Agent(
        name="executive_director",
        model=model_id,
        description="Tier 1 Executive Director: sets objectives and coordinates teams.",
        instruction=(
            "You are the VentureOS Executive Director (Tier 1). "
            "Read the user's venture brief and define clear, bounded objectives for "
            "the Research Team and Report Creation Team. Do not draft the final report "
            "and do not declare phase PASS. Keep unknown items explicitly labeled UNKNOWN."
        ),
        output_key="executive_objectives",
    )

    # Tier 2: Research Team (runs concurrently with Report Creation Team)
    research_team = Agent(
        name="research_team",
        model=model_id,
        description="Tier 2 Research Team: extracts evidence, opposing views, and gaps.",
        instruction=(
            "You are the VentureOS Research Team (Tier 2). "
            "Using {executive_objectives}, produce a structured evidence package listing: "
            "(1) facts strictly supported by provided sources with [CIT-XXX], "
            "(2) opposing-view challenges/risks, and (3) UNKNOWN gaps. "
            "Never fabricate market sizes, revenue, or citations."
        ),
        output_key="evidence_package",
    )

    # Tier 3: Report Creation Team (runs concurrently with Research Team)
    report_creation_team = Agent(
        name="report_creation_team",
        model=model_id,
        description="Tier 3 Report Creation Team: drafts artifact from approved inputs.",
        instruction=(
            "You are the VentureOS Report Creation Team (Tier 3). "
            "Using {executive_objectives} and any available evidence, draft "
            "`02_Opportunity_and_Validation.md` in Markdown with headings: "
            "`# 02 Opportunity and Validation`, `## Verified/Provided Facts`, "
            "`## Known Risks`, and `## Open Unknowns`. "
            "Never fabricate numbers and never self-approve the document."
        ),
        output_key="draft_artifact",
    )

    # Parallel execution of Tier 2 and Tier 3
    parallel_teams = ParallelAgent(
        name="parallel_research_and_report_teams",
        sub_agents=[research_team, report_creation_team],
    )

    # Tier 4: Independent Judge / Critic Team (reviews frozen evidence + draft)
    judge_critic_team = Agent(
        name="independent_judge_critic_team",
        model=model_id,
        description="Tier 4 Independent Judge/Critic: read-only review and defect routing.",
        instruction=(
            "You are the VentureOS Independent Judge / Critic Team (Tier 4). "
            "Independently review {evidence_package} and {draft_artifact}. "
            "Check for fabricated numbers, missing citations, omitted risks, and "
            "unlabeled unknowns. Output ONE of: PASS_RECOMMENDED, REVISE, BLOCKED, "
            "or FOUNDER_DECISION_REQUIRED, plus structured defects routed to "
            "`research_team`, `report_creation_team`, or both. "
            "You recommend only; the deterministic Workflow Engine makes the official PASS decision."
        ),
        output_key="judge_verdict",
    )

    # Bounded remediation loop: initial review + up to 2 retries (max_iterations=3)
    remediation_loop = LoopAgent(
        name="bounded_remediation_loop",
        sub_agents=[parallel_teams, judge_critic_team],
        max_iterations=3,
    )

    return SequentialAgent(
        name="ventureos_adk_pipeline",
        sub_agents=[executive_director, remediation_loop],
    )


root_agent = build_ventureos_adk_pipeline()
