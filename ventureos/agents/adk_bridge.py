"""Optional Google ADK bridge interface (Runtime Option A).

Keeps google-adk imports optional so M002 runs 100% locally with zero external
model calls while preserving a clean swap-in boundary for future milestones.
"""

from __future__ import annotations

from ventureos.agents.base import AgentResult, AgentTask


class ADKAgentBridge:
    runtime_mode = "ADK_BRIDGE_DISABLED_LOCAL_ONLY"

    def __init__(self, role_key: str, expert_id: str) -> None:
        self.role_key = role_key
        self.expert_id = expert_id

    def is_adk_available(self) -> bool:
        try:
            import google.adk  # type: ignore  # noqa: F401

            return True
        except ImportError:
            return False

    def execute(self, task: AgentTask) -> AgentResult:
        raise RuntimeError(
            "External Google ADK model execution is disabled in Milestone 002 "
            "(local-only boundary)."
        )
