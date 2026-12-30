"""Test-harness-only scripted Google ADK `BaseLlm` implementation.

STRICTLY FOR TESTS (`tests/`). NEVER import this module from `ventureos/`.

Capabilities:
- Subclasses `google.adk.models.base_llm.BaseLlm` (ADK 2.17.1 compatible).
- Overrides `capabilities` explicitly (`LlmCapabilities(output_schema_and_tools=True)`)
  to avoid ADK's deprecated name-based fallback `FutureWarning`.
- Thread- and async-safe call recorder tracking:
  `(agent_name, mode, start_ts, end_ts, prompt_excerpt, attempt)`.
- Attempt-keyed and agent-keyed scripted responses supporting:
  `str`, `dict`, `list`, Pydantic `BaseModel`, `types.Part` / `list[types.Part]`,
  `types.FunctionCall`, `LlmResponse`, or a callable `(ScriptedCallContext) -> Any`.
- Optional `asyncio.Event` concurrency barriers so tests can deterministically
  prove overlapping execution across parallel Wave 1 branches without sleeps.
- Strict network blocking context manager (`block_network_calls`) that fails
  immediately if any socket / HTTP / cloud Gemini API call is attempted.
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import threading
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Callable, Iterator, Mapping, Optional, Sequence
from unittest.mock import patch

from google.adk.models._capabilities import LlmCapabilities
from google.adk.models.base_llm import BaseLlm
from google.adk.models.base_llm_connection import BaseLlmConnection
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field


class NetworkBlockedError(RuntimeError):
    """Raised whenever an offline M004-R test attempts network or cloud API I/O."""


class UnscriptedModelCallError(AssertionError):
    """Raised when a scripted model receives a call with no matching scripted response."""


@dataclass(frozen=True)
class ScriptedCallRecord:
    """Immutable telemetry record for one scripted LLM invocation."""

    agent_name: str
    mode: str
    attempt: int
    start_ts: float
    end_ts: float
    started_at_iso: str
    ended_at_iso: str
    prompt_excerpt: str
    system_instruction_excerpt: str
    response_schema_name: Optional[str]
    response_excerpt: str
    has_function_calls: bool = False
    full_prompt: str = ""
    full_system_instruction: str = ""


@dataclass(frozen=True)
class ScriptedCallContext:
    """Context passed to dynamic response handler callables."""

    agent_name: str
    mode: str
    attempt: int
    llm_request: LlmRequest
    prompt_text: str
    system_instruction: str
    response_schema: Any


@dataclass
class ConcurrencyBarrier:
    """Deterministic `asyncio.Event` barrier for overlapping parallel ADK nodes.

    Every participant listed in `participants` calls `arrive_and_wait()` upon
    entering its model call. The barrier releases all participants once every
    required participant has entered (or raises `TimeoutError` after `timeout_s`).
    """

    participants: set[str]
    timeout_s: float = 10.0
    _arrived: set[str] = field(default_factory=set)
    _event: Optional[asyncio.Event] = None
    _loop: Optional[asyncio.AbstractEventLoop] = None
    _lock: Any = field(default_factory=threading.Lock)

    def _get_event(self) -> asyncio.Event:
        loop = asyncio.get_running_loop()
        with self._lock:
            if self._event is None or self._loop is not loop:
                self._event = asyncio.Event()
                self._loop = loop
            return self._event

    async def arrive_and_wait(self, agent_name: str) -> None:
        if agent_name not in self.participants:
            return
        event = self._get_event()
        with self._lock:
            self._arrived.add(agent_name)
            if self.participants.issubset(self._arrived):
                event.set()
        await asyncio.wait_for(event.wait(), timeout=self.timeout_s)

    @property
    def all_arrived(self) -> bool:
        with self._lock:
            return self.participants.issubset(self._arrived)

    def reset(self) -> None:
        with self._lock:
            self._arrived.clear()
            if self._event is not None:
                self._event.clear()


ScriptedResponseSpec = Any
ScriptedResponseFn = Callable[[ScriptedCallContext], ScriptedResponseSpec]

_AGENT_MARKER_RE = re.compile(r"\[AGENT:([A-Za-z0-9_.:-]+)\]")
_ROLE_MARKER_RE = re.compile(r"(?:You are|Role:)\s+([A-Za-z0-9_ -]{2,40})", re.IGNORECASE)


def _extract_prompt_text(llm_request: LlmRequest) -> str:
    parts: list[str] = []
    for content in llm_request.contents or ():
        role = content.role or "unknown"
        for part in content.parts or ():
            if part.text:
                parts.append(f"[{role}] {part.text}")
            elif part.function_response is not None:
                parts.append(f"[{role}:function_response:{part.function_response.name}] {part.function_response.response}")
            elif part.function_call is not None:
                parts.append(f"[{role}:function_call:{part.function_call.name}] {part.function_call.args}")
    return "\n".join(parts)


def _extract_system_instruction(llm_request: LlmRequest) -> str:
    sys_inst = getattr(llm_request.config, "system_instruction", None)
    if sys_inst is None:
        return ""
    if isinstance(sys_inst, str):
        return sys_inst
    if isinstance(sys_inst, types.Content):
        return "\n".join(p.text for p in (sys_inst.parts or ()) if p.text)
    return str(sys_inst)


def _infer_agent_name(explicit_name: Optional[str], model_name: str, sys_inst: str) -> str:
    if explicit_name:
        return explicit_name
    match = _AGENT_MARKER_RE.search(sys_inst)
    if match:
        return match.group(1)
    if model_name and model_name not in ("scripted-test-llm", "scripted"):
        return model_name
    match = _ROLE_MARKER_RE.search(sys_inst)
    if match:
        return match.group(1).strip().lower().replace(" ", "_")
    return "unknown_agent"


def _schema_name(schema: Any) -> Optional[str]:
    if schema is None:
        return None
    return getattr(schema, "__name__", None) or type(schema).__name__


class ScriptedLlmRecorder:
    """Shared thread-safe call log, attempt counter, and barrier registry."""

    def __init__(self, excerpt_chars: int = 240) -> None:
        self._lock = threading.RLock()
        self.excerpt_chars = excerpt_chars
        self.calls: list[ScriptedCallRecord] = []
        self._attempts: dict[str, int] = {}

    def next_attempt(self, agent_name: str) -> int:
        with self._lock:
            nxt = self._attempts.get(agent_name, 0) + 1
            self._attempts[agent_name] = nxt
            return nxt

    def record(self, rec: ScriptedCallRecord) -> None:
        with self._lock:
            self.calls.append(rec)

    def calls_for(self, agent_name: str) -> list[ScriptedCallRecord]:
        with self._lock:
            return [c for c in self.calls if c.agent_name == agent_name]

    def attempts_for(self, agent_name: str) -> int:
        with self._lock:
            return self._attempts.get(agent_name, 0)

    def overlaps(self, agent_a: str, agent_b: str) -> bool:
        """Return True if any call interval of `agent_a` overlaps `agent_b`."""
        with self._lock:
            a_calls = [c for c in self.calls if c.agent_name == agent_a]
            b_calls = [c for c in self.calls if c.agent_name == agent_b]
        for a in a_calls:
            for b in b_calls:
                if a.start_ts < b.end_ts and b.start_ts < a.end_ts:
                    return True
        return False

    def summary(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "agent_name": c.agent_name,
                    "mode": c.mode,
                    "attempt": c.attempt,
                    "start_ts": c.start_ts,
                    "end_ts": c.end_ts,
                    "response_schema": c.response_schema_name,
                    "has_function_calls": c.has_function_calls,
                    "prompt_excerpt": c.prompt_excerpt,
                    "response_excerpt": c.response_excerpt,
                }
                for c in self.calls
            ]

    def clear(self) -> None:
        with self._lock:
            self.calls.clear()
            self._attempts.clear()


class ScriptedLlm(BaseLlm):
    """Deterministic ADK `BaseLlm` subclass for offline M004-R integration tests.

    Example:
        recorder = ScriptedLlmRecorder()
        llm = ScriptedLlm(
            model="scripted-test-llm",
            agent_name="critic",
            mode="task",
            recorder=recorder,
            responses={
                ("critic", 1): CriticVerdict(...),
                ("critic", 2): CriticVerdict(...),
            },
        )
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    model: str = "scripted-test-llm"
    agent_name: Optional[str] = None
    mode: str = "single_turn"
    recorder: ScriptedLlmRecorder = Field(default_factory=ScriptedLlmRecorder, exclude=True)
    responses: dict[Any, ScriptedResponseSpec] = Field(default_factory=dict, exclude=True)
    default_handler: Optional[ScriptedResponseFn] = Field(default=None, exclude=True)
    barriers: list[ConcurrencyBarrier] = Field(default_factory=list, exclude=True)
    pre_call_events: dict[str, asyncio.Event] = Field(default_factory=dict, exclude=True)
    wait_before_return: dict[str, asyncio.Event] = Field(default_factory=dict, exclude=True)
    prompt_token_count: int = 100
    candidates_token_count: int = 50
    artificial_delay_s: float = 0.0
    strict_schema_validation: bool = True
    strict_network_block: bool = True

    @property
    def capabilities(self) -> LlmCapabilities:
        """Explicit capability declaration (avoids ADK FutureWarning)."""
        return LlmCapabilities(output_schema_and_tools=True)

    @classmethod
    def supported_models(cls) -> list[str]:
        return []

    def _resolve_response(self, ctx: ScriptedCallContext) -> ScriptedResponseSpec:
        # Priority: (agent_name, attempt) -> (agent_name, "*") -> agent_name -> ("*", attempt) -> default_handler
        for key in (
            (ctx.agent_name, ctx.attempt),
            (ctx.agent_name, "*"),
            ctx.agent_name,
            ("*", ctx.attempt),
            ("*", "*"),
        ):
            if key in self.responses:
                spec = self.responses[key]
                return spec(ctx) if callable(spec) else spec

        if self.default_handler is not None:
            return self.default_handler(ctx)

        raise UnscriptedModelCallError(
            f"No scripted response configured for agent={ctx.agent_name!r}, "
            f"attempt={ctx.attempt}, schema={_schema_name(ctx.response_schema)!r}."
        )

    def _coerce_llm_response(
        self,
        spec: ScriptedResponseSpec,
        response_schema: Any,
        *,
        use_finish_task: bool = False,
    ) -> tuple[LlmResponse, str, bool]:
        if isinstance(spec, LlmResponse):
            text_parts = [
                p.text for p in ((spec.content.parts or ()) if spec.content else ()) if p.text
            ]
            has_fc = bool(spec.get_function_calls())
            return spec, "\n".join(text_parts), has_fc

        has_fc = False
        if isinstance(spec, types.FunctionCall):
            parts = [types.Part(function_call=spec)]
            excerpt = f"FunctionCall({spec.name}, {spec.args})"
            has_fc = True
        elif isinstance(spec, types.Part):
            parts = [spec]
            has_fc = spec.function_call is not None
            excerpt = spec.text or repr(spec)
        elif isinstance(spec, Sequence) and not isinstance(spec, (str, bytes)) and all(
            isinstance(x, (types.Part, types.FunctionCall)) for x in spec
        ):
            parts = [
                types.Part(function_call=x) if isinstance(x, types.FunctionCall) else x
                for x in spec
            ]
            has_fc = any(p.function_call is not None for p in parts)
            excerpt = " | ".join(
                (p.text or (f"FunctionCall({p.function_call.name})" if p.function_call else repr(p)))
                for p in parts
            )
        elif isinstance(spec, BaseModel):
            if (
                self.strict_schema_validation
                and isinstance(response_schema, type)
                and issubclass(response_schema, BaseModel)
                and not isinstance(spec, response_schema)
            ):
                # Validate JSON compatibility with expected output_schema.
                response_schema.model_validate(spec.model_dump())
            if use_finish_task:
                fc_args = spec.model_dump(mode="json")
                parts = [
                    types.Part(
                        function_call=types.FunctionCall(name="finish_task", args=fc_args)
                    )
                ]
                excerpt = f"FunctionCall(finish_task, {json.dumps(fc_args, sort_keys=True)})"
                has_fc = True
            else:
                payload_text = spec.model_dump_json()
                parts = [types.Part.from_text(text=payload_text)]
                excerpt = payload_text
        elif isinstance(spec, (dict, list)):
            if (
                self.strict_schema_validation
                and isinstance(response_schema, type)
                and issubclass(response_schema, BaseModel)
            ):
                validated = response_schema.model_validate(spec)
                payload_dict: Any = validated.model_dump(mode="json")
                payload_text = validated.model_dump_json()
            else:
                payload_dict = spec
                payload_text = json.dumps(spec, sort_keys=True)
            if use_finish_task and isinstance(payload_dict, dict):
                parts = [
                    types.Part(
                        function_call=types.FunctionCall(name="finish_task", args=payload_dict)
                    )
                ]
                excerpt = f"FunctionCall(finish_task, {payload_text})"
                has_fc = True
            else:
                parts = [types.Part.from_text(text=payload_text)]
                excerpt = payload_text
        elif isinstance(spec, str):
            if (
                self.strict_schema_validation
                and isinstance(response_schema, type)
                and issubclass(response_schema, BaseModel)
            ):
                response_schema.model_validate_json(spec)
            parts = [types.Part.from_text(text=spec)]
            excerpt = spec
        else:
            raise TypeError(
                f"Unsupported scripted response type: {type(spec).__name__}."
            )

        usage = types.GenerateContentResponseUsageMetadata(
            prompt_token_count=self.prompt_token_count,
            candidates_token_count=self.candidates_token_count,
            total_token_count=self.prompt_token_count + self.candidates_token_count,
        )
        resp = LlmResponse(
            model_version=self.model,
            content=types.Content(role="model", parts=parts),
            partial=False,
            finish_reason=types.FinishReason.STOP,
            usage_metadata=usage,
        )
        return resp, excerpt, has_fc

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        del stream  # Scripted responses yield one terminal non-partial turn.

        sys_inst = _extract_system_instruction(llm_request)
        prompt_text = _extract_prompt_text(llm_request)
        agent_name = _infer_agent_name(self.agent_name, self.model, sys_inst)
        attempt = self.recorder.next_attempt(agent_name)
        response_schema = getattr(llm_request.config, "response_schema", None)

        start_ts = time.perf_counter()
        started_at_iso = datetime.now(timezone.utc).isoformat()

        if agent_name in self.pre_call_events:
            self.pre_call_events[agent_name].set()

        for barrier in self.barriers:
            await barrier.arrive_and_wait(agent_name)

        if self.artificial_delay_s > 0:
            await asyncio.sleep(self.artificial_delay_s)

        ctx = ScriptedCallContext(
            agent_name=agent_name,
            mode=self.mode,
            attempt=attempt,
            llm_request=llm_request,
            prompt_text=prompt_text,
            system_instruction=sys_inst,
            response_schema=response_schema,
        )

        if self.strict_network_block:
            with block_network_calls(context_label=f"ScriptedLlm:{agent_name}"):
                spec = self._resolve_response(ctx)
        else:
            spec = self._resolve_response(ctx)

        if agent_name in self.wait_before_return:
            await asyncio.wait_for(self.wait_before_return[agent_name].wait(), timeout=10.0)

        tools_dict = getattr(llm_request, "tools_dict", None) or {}
        finish_task_tool = tools_dict.get("finish_task")
        use_finish_task = finish_task_tool is not None
        recorded_schema = response_schema
        if recorded_schema is None and finish_task_tool is not None:
            recorded_schema = getattr(finish_task_tool, "output_schema", None)

        llm_response, resp_excerpt, has_fc = self._coerce_llm_response(
            spec,
            recorded_schema,
            use_finish_task=use_finish_task,
        )

        end_ts = time.perf_counter()
        ended_at_iso = datetime.now(timezone.utc).isoformat()
        exc = self.recorder.excerpt_chars
        self.recorder.record(
            ScriptedCallRecord(
                agent_name=agent_name,
                mode=self.mode,
                attempt=attempt,
                start_ts=start_ts,
                end_ts=end_ts,
                started_at_iso=started_at_iso,
                ended_at_iso=ended_at_iso,
                prompt_excerpt=prompt_text[:exc],
                system_instruction_excerpt=sys_inst[:exc],
                response_schema_name=_schema_name(recorded_schema),
                response_excerpt=resp_excerpt[:exc],
                has_function_calls=has_fc,
                full_prompt=prompt_text,
                full_system_instruction=sys_inst,
            )
        )
        yield llm_response

    def connect(self, llm_request: LlmRequest) -> BaseLlmConnection:  # type: ignore[override]
        raise NetworkBlockedError(
            f"Live LLM connect() is strictly forbidden in ScriptedLlm ({self.model})."
        )


def make_scripted_llm_factory(
    recorder: ScriptedLlmRecorder,
    responses: Mapping[Any, ScriptedResponseSpec],
    *,
    barriers: Optional[list[ConcurrencyBarrier]] = None,
    default_handler: Optional[ScriptedResponseFn] = None,
    prompt_token_count: int = 100,
    candidates_token_count: int = 50,
    artificial_delay_s: float = 0.0,
) -> Callable[[str, str], ScriptedLlm]:
    """Build a factory `(agent_name, mode) -> ScriptedLlm` sharing one recorder."""

    def _factory(agent_name: str, mode: str = "single_turn") -> ScriptedLlm:
        return ScriptedLlm(
            model=f"scripted:{agent_name}",
            agent_name=agent_name,
            mode=mode,
            recorder=recorder,
            responses=dict(responses),
            default_handler=default_handler,
            barriers=list(barriers or ()),
            prompt_token_count=prompt_token_count,
            candidates_token_count=candidates_token_count,
            artificial_delay_s=artificial_delay_s,
        )

    return _factory


@contextmanager
def block_network_calls(context_label: str = "M004-R offline test") -> Iterator[None]:
    """Fail immediately on any outbound socket, urllib, or cloud GenAI client attempt."""

    def _deny(*args: Any, **kwargs: Any) -> Any:
        target = args[0] if args else kwargs
        raise NetworkBlockedError(
            f"Outbound network/cloud call blocked in {context_label}: target={target!r}"
        )

    patches = [
        patch.object(socket, "create_connection", side_effect=_deny),
        patch.object(socket.socket, "connect", side_effect=_deny),
        patch.object(urllib.request, "urlopen", side_effect=_deny),
    ]

    try:
        import google.genai as _genai

        patches.append(patch.object(_genai.Client, "__init__", side_effect=_deny))
    except ImportError:
        pass

    try:
        import httpx as _httpx

        patches.append(patch.object(_httpx.Client, "send", side_effect=_deny))
        patches.append(patch.object(_httpx.AsyncClient, "send", side_effect=_deny))
    except ImportError:
        pass

    started = []
    try:
        for p in patches:
            started.append(p.start())
        yield
    finally:
        for p in reversed(patches):
            p.stop()
