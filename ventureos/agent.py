"""Local-only Google ADK placeholder for VentureOS Milestone 001.

NOTE: No external model calls are executed in Milestone 001. Full ADK
Executive/Researcher/Writer/Editor/Critic adapters will be wired in M002+.
"""

from __future__ import annotations

AGENT_TOPOLOGY = {
    "tier_1": "executive",
    "tier_2": "researcher",
    "tier_3a": "writer",
    "tier_3b": "editor",
    "tier_4": "critic_read_only",
}
