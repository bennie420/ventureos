"""Runtime mode configuration, model factory, and usage telemetry for VentureOS M004-R.

Enforces strict runtime boundaries:
- LOCAL_DETERMINISTIC (default): requires an explicit caller-supplied ADK BaseLlm
  instance (e.g. a test harness scripted BaseLlm) or explicit deterministic-only execution.
  Never fabricates a fallback model and never performs network calls.
- ADK_LOCAL_OLLAMA: verifies local Ollama endpoint reachability (fails closed with
  RuntimeError if unreachable; never falls back to cloud) and returns a LiteLlm instance
  configured without hardcoded credentials.
- ADK_CLOUD_GEMINI: defined for contract completeness only; unconditionally raises
  PermissionError until founder authorization is explicitly granted.
"""

from __future__ import annotations

import hashlib
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RuntimeMode(str, Enum):
    """Approved VentureOS runtime execution modes."""

    LOCAL_DETERMINISTIC = "LOCAL_DETERMINISTIC"
    ADK_LOCAL_OLLAMA = "ADK_LOCAL_OLLAMA"
    ADK_CLOUD_GEMINI = "ADK_CLOUD_GEMINI"


CLOUD_DISABLED_MESSAGE = "ADK_CLOUD_GEMINI is disabled: founder authorization required"


class LocalOllamaConfig(BaseModel):
    """Configuration for local-only Ollama inference via LiteLlm."""

    model: str = Field(
        default_factory=lambda: os.getenv("VENTUREOS_OLLAMA_MODEL", "ollama_chat/gemma4:12b")
    )
    api_base: str = Field(
        default_factory=lambda: os.getenv("OLLAMA_API_BASE", "http://localhost:11434")
    )
    max_concurrency: int = Field(default=1, ge=1)
    num_ctx: int = Field(default=12288, ge=8192, le=16384)
    timeout_s: int = Field(default=120, ge=1)


def check_ollama_reachable(api_base: str, timeout_s: float = 15.0) -> bool:
    """Probe the local Ollama `/api/tags` endpoint without falling back to cloud."""
    url = f"{api_base.rstrip('/')}/api/tags"
    if not (url.startswith("http://") or url.startswith("https://")):
        return False
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return 200 <= int(getattr(resp, "status", 0)) < 300
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return False


def build_model(
    mode: RuntimeMode | str = RuntimeMode.LOCAL_DETERMINISTIC,
    model_override: Optional[str] = None,
    scripted_llm: Optional[Any] = None,
    *,
    ollama_config: Optional[LocalOllamaConfig] = None,
    allow_deterministic_no_llm: bool = False,
) -> Any:
    """Construct the ADK model object for the requested RuntimeMode.

    Raises:
        PermissionError: unconditionally when `mode` is `ADK_CLOUD_GEMINI`.
        ValueError: when `LOCAL_DETERMINISTIC` has neither `scripted_llm` nor
            `allow_deterministic_no_llm=True`.
        TypeError: when `scripted_llm` is not an ADK `BaseLlm` instance.
        RuntimeError: when `ADK_LOCAL_OLLAMA` cannot reach the local Ollama server.
    """
    resolved_mode = mode if isinstance(mode, RuntimeMode) else RuntimeMode(mode)

    if resolved_mode == RuntimeMode.ADK_CLOUD_GEMINI:
        raise PermissionError(CLOUD_DISABLED_MESSAGE)

    if resolved_mode == RuntimeMode.LOCAL_DETERMINISTIC:
        if scripted_llm is not None:
            from google.adk.models.base_llm import BaseLlm

            if not isinstance(scripted_llm, BaseLlm):
                raise TypeError(
                    f"scripted_llm must be an instance of google.adk.models.base_llm.BaseLlm, "
                    f"got {type(scripted_llm).__name__}"
                )
            return scripted_llm
        if allow_deterministic_no_llm:
            return None
        raise ValueError(
            "LOCAL_DETERMINISTIC requires a caller-supplied BaseLlm instance "
            "(scripted_llm) or allow_deterministic_no_llm=True; "
            "no synthetic fallback model is permitted."
        )

    if resolved_mode == RuntimeMode.ADK_LOCAL_OLLAMA:
        cfg = ollama_config or LocalOllamaConfig()
        model_id = model_override or cfg.model
        probe_timeout = max(10.0, min(float(cfg.timeout_s), 15.0))
        if not check_ollama_reachable(cfg.api_base, timeout_s=probe_timeout):
            raise RuntimeError(
                f"Local Ollama endpoint is unreachable at {cfg.api_base}. "
                "Failing closed; cloud fallback is prohibited."
            )
        from google.adk.models.lite_llm import LiteLlm

        return LiteLlm(
            model=model_id,
            api_base=cfg.api_base,
            num_ctx=cfg.num_ctx,
            timeout=cfg.timeout_s,
        )

    raise ValueError(f"Unsupported runtime mode: {resolved_mode!r}")


@dataclass(frozen=True)
class UsageEntry:
    """Single observed model invocation telemetry record (no fabricated token counts)."""

    project_id: str
    team_name: str
    role_key: str
    model_id: str
    invocation_id: str
    latency_ms: int
    idempotency_key: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class UsageLogger:
    """Thread-safe latency, model ID, and observed token logger.

    Writes directly to BlackboardDB `budget_ledger` when a DB and project_id are attached.
    Token counts and cost are recorded ONLY when genuinely observed; missing counts are
    stored honestly as `None` (never synthesized).
    """

    def __init__(
        self,
        db: Optional[Any] = None,
        project_id: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._db = db
        self._project_id = project_id
        self._entries: List[UsageEntry] = []

    def attach_db(self, db: Any, project_id: str) -> None:
        """Attach or update the BlackboardDB persistence target."""
        with self._lock:
            self._db = db
            self._project_id = project_id

    @staticmethod
    def compute_idempotency_key(
        project_id: str,
        team_name: str,
        role_key: str,
        invocation_id: str,
        model_id: str,
    ) -> str:
        raw = f"{project_id}|{team_name}|{role_key}|{invocation_id}|{model_id}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def record(
        self,
        *,
        team_name: str,
        role_key: str,
        model_id: str,
        invocation_id: str,
        latency_ms: int,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        estimated_cost_usd: Optional[float] = None,
        project_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> UsageEntry:
        """Record an observed model call; persists idempotently if BlackboardDB attached."""
        with self._lock:
            pid = project_id or self._project_id or "UNKNOWN_PROJECT"
            idem_key = idempotency_key or self.compute_idempotency_key(
                pid, team_name, role_key, invocation_id, model_id
            )
            computed_total = total_tokens
            if (
                computed_total is None
                and input_tokens is not None
                and output_tokens is not None
            ):
                computed_total = int(input_tokens) + int(output_tokens)

            entry = UsageEntry(
                project_id=pid,
                team_name=team_name,
                role_key=role_key,
                model_id=model_id,
                invocation_id=invocation_id,
                latency_ms=max(0, int(latency_ms)),
                idempotency_key=idem_key,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=computed_total,
                estimated_cost_usd=estimated_cost_usd,
            )
            self._entries.append(entry)

            if self._db is not None and hasattr(self._db, "record_budget_usage"):
                from ventureos.schemas.models import BudgetLedgerRecord

                ledger_record = BudgetLedgerRecord(
                    project_id=entry.project_id,
                    team_name=entry.team_name,
                    role_key=entry.role_key,
                    invocation_id=entry.invocation_id,
                    input_tokens=int(entry.input_tokens) if entry.input_tokens is not None else 0,
                    output_tokens=int(entry.output_tokens) if entry.output_tokens is not None else 0,
                    total_tokens=int(entry.total_tokens) if entry.total_tokens is not None else 0,
                    estimated_cost_usd=(
                        float(entry.estimated_cost_usd)
                        if entry.estimated_cost_usd is not None
                        else 0.0
                    ),
                    latency_ms=float(entry.latency_ms),
                    model_id=entry.model_id,
                    idempotency_key=entry.idempotency_key,
                )
                self._db.record_budget_usage(ledger_record)
            return entry

    def entries(self) -> List[UsageEntry]:
        with self._lock:
            return list(self._entries)

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            observed_input = [e.input_tokens for e in self._entries if e.input_tokens is not None]
            observed_output = [e.output_tokens for e in self._entries if e.output_tokens is not None]
            observed_total = [e.total_tokens for e in self._entries if e.total_tokens is not None]
            observed_cost = [
                e.estimated_cost_usd for e in self._entries if e.estimated_cost_usd is not None
            ]
            return {
                "call_count": len(self._entries),
                "total_latency_ms": sum(e.latency_ms for e in self._entries),
                "models_used": sorted({e.model_id for e in self._entries}),
                "observed_input_tokens": sum(observed_input) if observed_input else None,
                "observed_output_tokens": sum(observed_output) if observed_output else None,
                "observed_total_tokens": sum(observed_total) if observed_total else None,
                "observed_cost_usd": sum(observed_cost) if observed_cost else None,
                "calls_with_missing_token_usage": sum(
                    1 for e in self._entries if e.total_tokens is None
                ),
            }
