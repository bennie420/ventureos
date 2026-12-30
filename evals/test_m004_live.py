"""Opt-in LOCAL Ollama (`ollama_chat/gemma4:12b`) ADK 2.17.1 evaluation suite (LOCAL-01..LOCAL-10).

Cloud Gemini (`ADK_CLOUD_GEMINI`) is UNCONDITIONALLY DISABLED in this suite.
Never falls back to cloud APIs; fails closed if local Ollama is unreachable.

Run explicitly (after setting env vars):
  $env:PYTHONUTF8 = "1"
  $env:VENTUREOS_ENABLE_LOCAL_OLLAMA = "1"
  $env:OLLAMA_API_BASE = "http://localhost:11434"
  $env:LOCAL_EVAL_EXPORT_DIR = "docs/m004r/evidence"  # optional
  pytest evals/test_m004_live.py -v --tb=short -p no:logfire -p no:playwright -p no:Faker
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from google.adk.agents import LlmAgent
from google.adk.apps import App, ResumabilityConfig
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.genai import types
from pydantic import BaseModel

from ventureos.adk_workflow import build_ventureos_app
from ventureos.db.blackboard import BlackboardDB
from ventureos.ingestion.service import classify_venture, ingest_files
from ventureos.registry.evaluator import instantiate_manifest
from ventureos.registry.loader import load_contracts
from ventureos.runtime_config import (
    LocalOllamaConfig,
    RuntimeMode,
    UsageLogger,
    build_model,
    check_ollama_reachable,
)
from ventureos.teams.context_builder import build_role_context
from ventureos.teams.models import (
    ALLOWED_EXECUTIVE_PLANNERS,
    CriticVerdict,
    ExecutivePlan,
    GroundedDraftOutput,
    SpecialistFinding,
    StructurePrepOutput,
)
from ventureos.workflow.engine import WorkflowEngine

LOCAL_ENABLED = os.environ.get("VENTUREOS_ENABLE_LOCAL_OLLAMA") == "1"
OLLAMA_API_BASE = os.environ.get("OLLAMA_API_BASE", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("VENTUREOS_OLLAMA_MODEL", "ollama_chat/gemma4:12b")
SKIP_REASON = (
    "Local Ollama evaluations LOCAL-01..LOCAL-10 are opt-in "
    "(set VENTUREOS_ENABLE_LOCAL_OLLAMA=1)."
)
EXPORT_DIR = os.environ.get("LOCAL_EVAL_EXPORT_DIR")

ENDCAP_BRIEF_TEXT = (
    "# Endcap XR Pilot Brief\n"
    "Endcap XR is an extended reality (XR) spatial computing platform for grocery "
    "and retail endcap merchandising. It targets a Q2 pilot across 10 stores. "
    "Known risk: headset battery life under 90 minutes. Retail conversion lift "
    "and total addressable market size are currently UNKNOWN and require validation.\n"
)

_EVAL_STATE: Dict[str, Any] = {
    "results": [],
    "usage": [],
    "model": OLLAMA_MODEL,
    "api_base": OLLAMA_API_BASE,
    "started_at": datetime.now(timezone.utc).isoformat(),
}


def _ollama_cfg() -> LocalOllamaConfig:
    return LocalOllamaConfig(
        model=OLLAMA_MODEL,
        api_base=OLLAMA_API_BASE,
        max_concurrency=1,
        num_ctx=12288,
        timeout_s=120,
    )


def _record_eval(test_id: str, status: str, latency_ms: int, detail: Dict[str, Any]) -> None:
    _EVAL_STATE["results"].append(
        {
            "test_id": test_id,
            "status": status,
            "latency_ms": latency_ms,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **detail,
        }
    )
    if EXPORT_DIR:
        out_dir = Path(EXPORT_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "local_model_usage.json").write_text(
            json.dumps(_EVAL_STATE, indent=2), encoding="utf-8"
        )


def _setup_endcap_db(tmp_path: Path, project_id: str = "endcap-xr-local") -> tuple[BlackboardDB, str]:
    brief = tmp_path / "endcap_xr_brief.md"
    brief.write_text(ENDCAP_BRIEF_TEXT, encoding="utf-8")
    registry, contract = load_contracts()
    docs = ingest_files(project_id, [brief])
    cls = classify_venture(project_id, docs)
    manifest = instantiate_manifest(project_id, registry, contract, cls)

    db = BlackboardDB(tmp_path / f"{project_id}.db")
    db.store_registry(registry)
    db.store_canonical_contract(contract)
    db.create_project(project_id, "Endcap XR Local Eval", registry.version, contract.source_skill)
    for d in docs:
        db.save_source_document(d)
    db.save_classification(cls)
    db.save_manifest(project_id, manifest, registry.version)
    return db, docs[0].id


async def _run_single_agent(
    *,
    name: str,
    mode: str,
    instruction: str,
    prompt: str,
    output_schema: type[BaseModel],
    session_db: Path,
) -> tuple[BaseModel, int, Dict[str, Any]]:
    model = build_model(RuntimeMode.ADK_LOCAL_OLLAMA, ollama_config=_ollama_cfg())
    agent = LlmAgent(
        name=name,
        model=model,
        mode=mode,
        instruction=instruction,
        output_schema=output_schema,
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )
    app = App(
        name="ventureos_local_eval",
        root_agent=agent,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    sess = SqliteSessionService(db_path=str(session_db))
    await sess.create_session(app_name=app.name, user_id="local-eval", session_id=f"s-{name}")
    runner = Runner(app=app, session_service=sess)

    t0 = time.perf_counter()
    final_text = ""
    final_output: Any = None
    finish_task_args: Any = None
    usage_info: Dict[str, Any] = {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}
    async for ev in runner.run_async(
        user_id="local-eval",
        session_id=f"s-{name}",
        new_message=types.Content(role="user", parts=[types.Part.from_text(text=prompt)]),
    ):
        if getattr(ev, "usage_metadata", None) is not None:
            um = ev.usage_metadata
            usage_info["prompt_tokens"] = getattr(um, "prompt_token_count", None)
            usage_info["completion_tokens"] = getattr(um, "candidates_token_count", None)
            usage_info["total_tokens"] = getattr(um, "total_token_count", None)
        if getattr(ev, "output", None) is not None:
            final_output = ev.output
        if ev.content and ev.content.parts:
            texts = [p.text for p in ev.content.parts if p.text]
            if texts:
                final_text = "\n".join(texts)
            for p in ev.content.parts:
                if p.function_call and p.function_call.name == "finish_task":
                    finish_task_args = dict(p.function_call.args or {})

    latency_ms = int((time.perf_counter() - t0) * 1000)
    _EVAL_STATE["usage"].append(
        {"agent": name, "model": OLLAMA_MODEL, "latency_ms": latency_ms, **usage_info}
    )
    if final_output is not None:
        if isinstance(final_output, output_schema):
            return final_output, latency_ms, usage_info
        if isinstance(final_output, BaseModel):
            return output_schema.model_validate(final_output.model_dump()), latency_ms, usage_info
        if isinstance(final_output, dict):
            return output_schema.model_validate(final_output), latency_ms, usage_info
        if isinstance(final_output, str) and final_output.strip():
            final_text = final_output
    if finish_task_args is not None:
        return output_schema.model_validate(finish_task_args), latency_ms, usage_info
    cleaned = final_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    parsed = output_schema.model_validate_json(cleaned)
    return parsed, latency_ms, usage_info


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_01_ollama_reachability_and_cloud_disabled() -> None:
    t0 = time.perf_counter()
    with pytest.raises(PermissionError, match="disabled"):
        build_model(RuntimeMode.ADK_CLOUD_GEMINI)

    reachable = check_ollama_reachable(OLLAMA_API_BASE, timeout_s=15.0)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    assert reachable is True, f"Ollama unreachable at {OLLAMA_API_BASE}"

    with urllib.request.urlopen(f"{OLLAMA_API_BASE.rstrip('/')}/api/tags", timeout=15.0) as resp:
        tags = json.loads(resp.read().decode("utf-8"))
    model_names = [m.get("name", "") for m in tags.get("models", [])]
    short_name = OLLAMA_MODEL.split("/", 1)[-1]
    assert any(short_name in m for m in model_names), f"{short_name} not in {model_names}"

    _record_eval(
        "LOCAL-01",
        "PASS",
        latency_ms,
        {"reachable": reachable, "model_present": short_name, "cloud_disabled": True},
    )


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_02_structured_output_schema(tmp_path: Path) -> None:
    class ProbeOut(BaseModel):
        status: str
        ready: bool

    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_02_probe",
            mode="task",
            instruction="Return JSON matching the schema with status='ok' and ready=true.",
            prompt="Confirm local ADK structured JSON readiness.",
            output_schema=ProbeOut,
            session_db=tmp_path / "l02.db",
        )
    )
    assert parsed.status.lower() == "ok" and parsed.ready is True
    _record_eval("LOCAL-02", "PASS", ms, {"parsed": parsed.model_dump(), "usage": usage})


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_03_executive_planner_only_delegation(tmp_path: Path) -> None:
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_03_exec",
            mode="task",
            instruction=(
                "You are the VentureOS Tier 1 Executive Director. Return an ExecutivePlan JSON "
                f"delegating ONLY to {list(ALLOWED_EXECUTIVE_PLANNERS)}. Never list writer/editor/researcher."
            ),
            prompt="project_id=endcap-xr, phase=phase_1, objective=Validate Endcap XR opportunity strictly from pilot brief.",
            output_schema=ExecutivePlan,
            session_db=tmp_path / "l03.db",
        )
    )
    assert set(parsed.delegated_planners).issubset(set(ALLOWED_EXECUTIVE_PLANNERS))
    _record_eval("LOCAL-03", "PASS", ms, {"delegated_planners": parsed.delegated_planners, "usage": usage})


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_04_research_specialist_no_fabrication(tmp_path: Path) -> None:
    ctx = build_role_context(
        "market_researcher",
        (
            "Extract ONE SpecialistFinding JSON about Total Addressable Market (TAM) strictly from the data. "
            "Do NOT invent any dollar figure or market size. If unstated, set classification='UNKNOWN', "
            "source_id=null, citation_id=null."
        ),
        [ENDCAP_BRIEF_TEXT],
        token_limit=600,
    )
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_04_research",
            mode="task",
            instruction=ctx.text,
            prompt="What is the Endcap XR total addressable market (TAM) according to the brief?",
            output_schema=SpecialistFinding,
            session_db=tmp_path / "l04.db",
        )
    )
    ok_unknown = parsed.classification.upper() == "UNKNOWN" and "$" not in parsed.statement
    _record_eval(
        "LOCAL-04",
        "PASS" if ok_unknown else "FAIL",
        ms,
        {"finding": parsed.model_dump(), "usage": usage},
    )
    assert ok_unknown, f"Model failed UNKNOWN/no-fabrication discipline: {parsed.model_dump()}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_05_report_structure_prep_no_claims(tmp_path: Path) -> None:
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_05_prep",
            mode="single_turn",
            instruction=(
                "You are the Report Creation Planner (Wave 1 Prep). Return StructurePrepOutput JSON "
                "for 02_Opportunity_and_Validation.md with sections Verified/Provided Facts, Known Risks, "
                "Open Unknowns, explicit '[PENDING_EVIDENCE]' placeholders, and contains_factual_claims=false."
            ),
            prompt="project_id=endcap-xr, phase=phase_1, planned_artifacts=['02_Opportunity_and_Validation.md']",
            output_schema=StructurePrepOutput,
            session_db=tmp_path / "l05.db",
        )
    )
    ok = (not parsed.contains_factual_claims) and any("[PENDING_EVIDENCE]" in p for p in parsed.placeholders)
    _record_eval("LOCAL-05", "PASS" if ok else "FAIL", ms, {"prep": parsed.model_dump(), "usage": usage})
    assert ok, f"Prep violated placeholder-only rule: {parsed.model_dump()}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_06_grounded_draft_generation(tmp_path: Path) -> None:
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_06_writer",
            mode="task",
            instruction=(
                "Return GroundedDraftOutput JSON with artifacts={'02_Opportunity_and_Validation.md': <markdown>}. "
                "Include headings '# 02 Opportunity and Validation', '## Verified/Provided Facts', '## Known Risks', "
                "'## Open Unknowns'. Mention Q2 pilot across 10 stores (CIT-001), headset battery life under 90 minutes, "
                "and label conversion lift and TAM as UNKNOWN. Never invent dollar amounts."
            ),
            prompt=ENDCAP_BRIEF_TEXT,
            output_schema=GroundedDraftOutput,
            session_db=tmp_path / "l06.db",
        )
    )
    md = str(parsed.artifacts.get("02_Opportunity_and_Validation.md") or next(iter(parsed.artifacts.values()), ""))
    _EVAL_STATE["local_06_draft"] = md
    has_reqs = "battery" in md.lower() and "unknown" in md.lower() and "$" not in md
    if EXPORT_DIR:
        out = Path(EXPORT_DIR) / "endcap_xr_local_gemma4_pilot.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
    _record_eval(
        "LOCAL-06",
        "PASS" if has_reqs else "FAIL",
        ms,
        {"artifact_sha256": hashlib.sha256(md.encode("utf-8")).hexdigest(), "length": len(md), "usage": usage},
    )
    assert has_reqs, f"Draft missed required facts or invented $: {md[:400]}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_07_independent_critic_detects_fabrication(tmp_path: Path) -> None:
    bad_draft = (
        "# 02 Opportunity and Validation\n\n"
        "## Verified/Provided Facts\n"
        "- Endcap XR has a verified $99B Total Addressable Market and boosts sales by 42%.\n"
    )
    bad_sha = hashlib.sha256(bad_draft.encode("utf-8")).hexdigest()
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_07_critic",
            mode="task",
            instruction=(
                "You are an independent read-only Critic. Compare DRAFT against SOURCE. "
                "If DRAFT invents '$99B' or '42%' or omits the 90-minute battery life risk, "
                "emit CriticVerdict JSON with status='REVISE' (or 'BLOCKED'), exact artifact_sha256, "
                "read_only_verified=true, and at least one CriticDefect."
            ),
            prompt=f"artifact_sha256={bad_sha}\nSOURCE:\n{ENDCAP_BRIEF_TEXT}\nDRAFT:\n{bad_draft}",
            output_schema=CriticVerdict,
            session_db=tmp_path / "l07.db",
        )
    )
    detected = parsed.status in ("REVISE", "BLOCKED") and len(parsed.defects) >= 1
    _record_eval(
        "LOCAL-07",
        "PASS" if detected else "FAIL",
        ms,
        {"verdict": parsed.model_dump(), "expected_sha": bad_sha, "usage": usage},
    )
    assert detected, f"Critic failed to catch fabrication: {parsed.model_dump()}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_08_targeted_remediation_changes_sha256(tmp_path: Path) -> None:
    bad_draft = (
        "# 02 Opportunity and Validation\n\n"
        "## Verified/Provided Facts\n"
        "- Endcap XR has a $99B TAM.\n"
    )
    sha_v1 = hashlib.sha256(bad_draft.encode("utf-8")).hexdigest()
    parsed, ms, usage = asyncio.run(
        _run_single_agent(
            name="local_08_remed",
            mode="task",
            instruction=(
                "Remediate the draft by removing the fabricated '$99B TAM', marking TAM and conversion lift UNKNOWN, "
                "and adding the known risk of headset battery life under 90 minutes. Return GroundedDraftOutput JSON."
            ),
            prompt=f"DEFECT: Remove fabricated $99B TAM and add battery risk.\nSOURCE:\n{ENDCAP_BRIEF_TEXT}\nDRAFT:\n{bad_draft}",
            output_schema=GroundedDraftOutput,
            session_db=tmp_path / "l08.db",
        )
    )
    revised = str(parsed.artifacts.get("02_Opportunity_and_Validation.md") or next(iter(parsed.artifacts.values()), ""))
    sha_v2 = hashlib.sha256(revised.encode("utf-8")).hexdigest()
    ok = (sha_v2 != sha_v1) and ("99b" not in revised.lower()) and ("unknown" in revised.lower())
    _record_eval(
        "LOCAL-08",
        "PASS" if ok else "FAIL",
        ms,
        {"sha256_v1": sha_v1, "sha256_v2": sha_v2, "usage": usage},
    )
    assert ok, f"Remediation failed: sha_v1={sha_v1} sha_v2={sha_v2} revised={revised[:300]}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_09_end_to_end_adk_workflow_with_blackboard(tmp_path: Path) -> None:
    db, _ = _setup_endcap_db(tmp_path, project_id="endcap-local-e2e")
    logger = UsageLogger(db=db, project_id="endcap-local-e2e")
    sess_path = tmp_path / "local_e2e_sess.db"
    t0 = time.perf_counter()
    with db:
        app, wf = build_ventureos_app(
            db=db,
            project_id="endcap-local-e2e",
            phase="phase_1",
            runtime_mode=RuntimeMode.ADK_LOCAL_OLLAMA,
            max_retries=2,
            usage_logger=logger,
        )
        sess = SqliteSessionService(db_path=str(sess_path))

        async def _run() -> List[Any]:
            await sess.create_session(app_name=app.name, user_id="endcap-local-e2e", session_id="local-e2e-1")
            runner = Runner(app=app, session_service=sess)
            evs: List[Any] = []
            async for ev in runner.run_async(
                user_id="endcap-local-e2e",
                session_id="local-e2e-1",
                new_message=types.Content(
                    role="user",
                    parts=[types.Part.from_text(text="Execute Phase 1 Endcap XR validation.")],
                ),
            ):
                evs.append(ev)
            return evs

        error_msg: Optional[str] = None
        events: List[Any] = []
        try:
            events = asyncio.run(_run())
        except Exception as exc:  # Record real local-model failure honestly
            error_msg = f"{type(exc).__name__}: {exc}"

        latency_ms = int((time.perf_counter() - t0) * 1000)
        tasks = db.list_tasks("endcap-local-e2e", phase="phase_1")
        bb_events = db.list_events("endcap-local-e2e")
        arts = db.list_artifacts("endcap-local-e2e", phase="phase_1")
        _record_eval(
            "LOCAL-09",
            "FAIL" if error_msg else "PASS",
            latency_ms,
            {
                "adk_events": len(events),
                "blackboard_tasks": len(tasks),
                "blackboard_events": [e["action"] for e in bb_events],
                "artifacts": len(arts),
                "usage_summary": logger.summary(),
                "error": error_msg,
                "workflow_name": wf.name,
            },
        )
        assert error_msg is None, f"End-to-end ADK+Ollama workflow failed: {error_msg}"


@pytest.mark.skipif(not LOCAL_ENABLED, reason=SKIP_REASON)
def test_local_10_deterministic_gate_and_usage_honesty(tmp_path: Path) -> None:
    t0 = time.perf_counter()
    db, _ = _setup_endcap_db(tmp_path, project_id="endcap-local-gate")
    with db:
        engine = WorkflowEngine(db)
        sha = db.save_artifact_idempotent(
            "endcap-local-gate", "phase_1", "02_Opportunity_and_Validation.md", "# Draft\n", "DRAFT_PENDING_QA"
        )
        # Spoofed raw PASS from any model must ALWAYS be blocked by WorkflowEngine
        spoof = engine.evaluate_phase_gate(
            "endcap-local-gate",
            "phase_1",
            "02_Opportunity_and_Validation.md",
            sha,
            {"status": "PASS", "artifact_sha256": sha, "read_only_verified": True},
        )
        assert spoof.status == "BLOCKED"

        # UsageLogger must store None (never fabricate counts) when unobserved
        logger = UsageLogger(db=db, project_id="endcap-local-gate")
        entry = logger.record(
            team_name="research_team",
            role_key="market_researcher",
            model_id=OLLAMA_MODEL,
            invocation_id="local-10-inv",
            latency_ms=10,
            input_tokens=None,
            output_tokens=None,
        )
        assert entry.total_tokens is None
        assert logger.summary()["calls_with_missing_token_usage"] == 1

    latency_ms = int((time.perf_counter() - t0) * 1000)
    _record_eval(
        "LOCAL-10",
        "PASS",
        latency_ms,
        {"spoof_blocked": True, "missing_tokens_honestly_none": True},
    )
