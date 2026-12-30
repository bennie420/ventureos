"""Global, team, and agent-level budget controls with reserved Critic budget and DB persistence."""

from __future__ import annotations

import threading
import uuid
from typing import TYPE_CHECKING, Any, Dict, Optional

from pydantic import BaseModel, Field

from ventureos.schemas.models import BudgetLedgerRecord

if TYPE_CHECKING:
    from ventureos.db.blackboard import BlackboardDB


class BudgetExceededError(RuntimeError):
    """Raised when a global, team, agent, or reserved Critic budget cap is breached."""


class BudgetConfig(BaseModel):
    global_token_cap: int = 100000
    reserved_critic_tokens: int = 20000
    team_token_caps: Dict[str, int] = Field(
        default_factory=lambda: {
            "executive": 10000,
            "research": 35000,
            "document": 35000,
            "critic": 20000,
        }
    )
    agent_token_caps: Dict[str, int] = Field(default_factory=dict)
    default_agent_token_cap: int = 15000


class BudgetLedger:
    """Thread-safe token/cost ledger enforcing global, team, agent, and reserved Critic caps.

    Optionally persists every charge idempotently to BlackboardDB's `budget_ledger` table
    and reloads totals cleanly across restarts.
    """

    def __init__(
        self,
        config: BudgetConfig | None = None,
        db: Optional[BlackboardDB] = None,
        project_id: Optional[str] = None,
    ) -> None:
        if db is not None and not project_id:
            raise ValueError("project_id is required when db is provided to BudgetLedger.")
        self.config = config or BudgetConfig()
        self.db = db
        self.project_id = project_id
        self._lock = threading.RLock()
        self.global_used: int = 0
        self.team_used: Dict[str, int] = {}
        self.agent_used: Dict[str, int] = {}
        if self.db is not None and self.project_id:
            self.reload()

    def reload(self) -> None:
        """Reload cumulative usage totals from BlackboardDB if attached."""
        with self._lock:
            if self.db is None or not self.project_id:
                return
            totals = self.db.get_budget_totals(self.project_id)
            self.global_used = int(totals["global_used"])
            self.team_used = dict(totals["team_used"])
            self.agent_used = dict(totals["agent_used"])

    def _validate_caps(
        self,
        team_name: str,
        role_key: str,
        tokens: int,
        global_used: int,
        team_used: Dict[str, int],
        agent_used: Dict[str, int],
    ) -> tuple[int, int, int]:
        new_global = global_used + tokens
        if new_global > self.config.global_token_cap:
            raise BudgetExceededError(
                f"Global budget exceeded: {new_global} > {self.config.global_token_cap}."
            )

        # Reserved Critic budget cannot be consumed by non-Critic teams (T-51)
        if team_name != "critic":
            non_critic_pool = self.config.global_token_cap - self.config.reserved_critic_tokens
            non_critic_used = sum(
                used for t, used in team_used.items() if t != "critic"
            )
            if non_critic_used + tokens > non_critic_pool:
                raise BudgetExceededError(
                    f"Non-Critic team '{team_name}' attempted to consume reserved Critic budget "
                    f"({non_critic_used + tokens} > {non_critic_pool})."
                )

        team_cap = self.config.team_token_caps.get(team_name, self.config.global_token_cap)
        new_team = team_used.get(team_name, 0) + tokens
        if new_team > team_cap:
            raise BudgetExceededError(
                f"Team '{team_name}' budget exceeded: {new_team} > {team_cap}."
            )

        agent_cap = self.config.agent_token_caps.get(role_key, self.config.default_agent_token_cap)
        new_agent = agent_used.get(role_key, 0) + tokens
        if new_agent > agent_cap:
            raise BudgetExceededError(
                f"Agent '{role_key}' budget exceeded: {new_agent} > {agent_cap}."
            )

        return new_global, new_team, new_agent

    def charge(
        self,
        team_name: str,
        role_key: str,
        tokens: int,
        *,
        invocation_id: str = "",
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        estimated_cost_usd: float = 0.0,
        latency_ms: float = 0.0,
        model_id: str = "",
        idempotency_key: Optional[str] = None,
    ) -> bool:
        """Atomically charge tokens against budget caps.

        Returns True if the charge was newly recorded, False if skipped as an idempotent replay.
        Raises BudgetExceededError (fail closed) before any cap is breached.
        """
        if tokens < 0:
            raise ValueError("Token charge must be non-negative.")

        eff_in = input_tokens if input_tokens is not None else tokens
        eff_out = output_tokens if output_tokens is not None else 0

        with self._lock:
            if self.db is not None and self.project_id:
                eff_key = idempotency_key or (
                    f"{team_name}:{role_key}:{invocation_id}:{uuid.uuid4().hex}"
                )
                with self.db._write_tx() as conn:
                    # Idempotent replay short-circuit: never double-charge or false-exceed
                    existing = conn.execute(
                        "SELECT 1 FROM budget_ledger WHERE project_id = ? AND idempotency_key = ?",
                        (self.project_id, eff_key),
                    ).fetchone()
                    if existing is not None:
                        self.reload()
                        return False

                    totals = self.db.get_budget_totals(self.project_id)
                    cur_global = int(totals["global_used"])
                    cur_team = dict(totals["team_used"])
                    cur_agent = dict(totals["agent_used"])

                    new_global, new_team, new_agent = self._validate_caps(
                        team_name, role_key, tokens, cur_global, cur_team, cur_agent
                    )

                    record = BudgetLedgerRecord(
                        project_id=self.project_id,
                        team_name=team_name,
                        role_key=role_key,
                        invocation_id=invocation_id,
                        input_tokens=eff_in,
                        output_tokens=eff_out,
                        total_tokens=tokens,
                        estimated_cost_usd=estimated_cost_usd,
                        latency_ms=latency_ms,
                        model_id=model_id,
                        idempotency_key=eff_key,
                    )
                    inserted = self.db.record_budget_usage(record)
                    if inserted:
                        self.global_used = new_global
                        cur_team[team_name] = new_team
                        cur_agent[role_key] = new_agent
                        self.team_used = cur_team
                        self.agent_used = cur_agent
                    return inserted

            new_global, new_team, new_agent = self._validate_caps(
                team_name,
                role_key,
                tokens,
                self.global_used,
                self.team_used,
                self.agent_used,
            )
            self.global_used = new_global
            self.team_used[team_name] = new_team
            self.agent_used[role_key] = new_agent
            return True

    def remaining_pool(self, team_name: str, role_key: Optional[str] = None) -> int:
        """Return remaining spendable tokens for a team (and optional agent) without breaching caps."""
        with self._lock:
            if self.db is not None and self.project_id:
                self.reload()
            global_rem = self.config.global_token_cap - self.global_used
            team_cap = self.config.team_token_caps.get(team_name, self.config.global_token_cap)
            team_rem = team_cap - self.team_used.get(team_name, 0)
            candidates = [global_rem, team_rem]
            if team_name != "critic":
                non_critic_pool = self.config.global_token_cap - self.config.reserved_critic_tokens
                non_critic_used = sum(
                    used for t, used in self.team_used.items() if t != "critic"
                )
                candidates.append(non_critic_pool - non_critic_used)
            if role_key is not None:
                agent_cap = self.config.agent_token_caps.get(
                    role_key, self.config.default_agent_token_cap
                )
                candidates.append(agent_cap - self.agent_used.get(role_key, 0))
            return max(0, min(candidates))

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            if self.db is not None and self.project_id:
                self.reload()
            non_critic_pool = max(
                0, self.config.global_token_cap - self.config.reserved_critic_tokens
            )
            non_critic_used = sum(
                used for t, used in self.team_used.items() if t != "critic"
            )
            critic_used = self.team_used.get("critic", 0)
            return {
                "global_used": self.global_used,
                "global_cap": self.config.global_token_cap,
                "team_used": dict(self.team_used),
                "agent_used": dict(self.agent_used),
                "reserved_critic_tokens": self.config.reserved_critic_tokens,
                "non_critic_remaining": max(0, non_critic_pool - non_critic_used),
                "critic_remaining": max(
                    0,
                    min(
                        self.config.global_token_cap - self.global_used,
                        self.config.team_token_caps.get("critic", self.config.reserved_critic_tokens)
                        - critic_used,
                    ),
                ),
            }
