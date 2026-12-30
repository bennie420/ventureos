"""Global, team, and agent-level budget controls with reserved Critic budget (M004 v1.1)."""

from __future__ import annotations

from typing import Dict

from pydantic import BaseModel


class BudgetExceededError(RuntimeError):
    """Raised when a global, team, agent, or reserved Critic budget cap is breached."""


class BudgetConfig(BaseModel):
    global_token_cap: int = 100000
    reserved_critic_tokens: int = 20000
    team_token_caps: Dict[str, int] = {
        "executive": 10000,
        "research": 35000,
        "document": 35000,
        "critic": 20000,
    }
    agent_token_caps: Dict[str, int] = {}
    default_agent_token_cap: int = 15000


class BudgetLedger:
    """Tracks and enforces token consumption across global, team, and agent scopes."""

    def __init__(self, config: BudgetConfig | None = None) -> None:
        self.config = config or BudgetConfig()
        self.global_used: int = 0
        self.team_used: Dict[str, int] = {}
        self.agent_used: Dict[str, int] = {}

    def charge(self, team_name: str, role_key: str, tokens: int) -> None:
        if tokens < 0:
            raise ValueError("Token charge must be non-negative.")

        new_global = self.global_used + tokens
        if new_global > self.config.global_token_cap:
            raise BudgetExceededError(
                f"Global budget exceeded: {new_global} > {self.config.global_token_cap}."
            )

        # Reserved Critic budget cannot be consumed by non-Critic teams (T-51)
        if team_name != "critic":
            non_critic_pool = self.config.global_token_cap - self.config.reserved_critic_tokens
            non_critic_used = sum(
                used for t, used in self.team_used.items() if t != "critic"
            )
            if non_critic_used + tokens > non_critic_pool:
                raise BudgetExceededError(
                    f"Non-Critic team '{team_name}' attempted to consume reserved Critic budget "
                    f"({non_critic_used + tokens} > {non_critic_pool})."
                )

        team_cap = self.config.team_token_caps.get(team_name, self.config.global_token_cap)
        new_team = self.team_used.get(team_name, 0) + tokens
        if new_team > team_cap:
            raise BudgetExceededError(
                f"Team '{team_name}' budget exceeded: {new_team} > {team_cap}."
            )

        agent_cap = self.config.agent_token_caps.get(role_key, self.config.default_agent_token_cap)
        new_agent = self.agent_used.get(role_key, 0) + tokens
        if new_agent > agent_cap:
            raise BudgetExceededError(
                f"Agent '{role_key}' budget exceeded: {new_agent} > {agent_cap}."
            )

        self.global_used = new_global
        self.team_used[team_name] = new_team
        self.agent_used[role_key] = new_agent
