"""Opt-in live Google ADK / Gemini 3.5 Flash Lite evaluations (L-01..L-06).

Requires:
  $env:GEMINI_API_KEY = "<your-key>"
  $env:VENTUREOS_ENABLE_LIVE_ADK = "1"
  $env:VENTUREOS_MODEL = "gemini-3.5-flash-lite"  # optional default

Uses at most 7 calls total (well inside 15 RPM / 250K TPM / 500 RPD free tier).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from ventureos.teams.benchmark import score_opportunity_doc
from ventureos.teams.budget import BudgetConfig, BudgetLedger
from ventureos.teams.context_builder import build_role_context
from ventureos.teams.provenance import CuratedSource

LIVE_ENABLED = os.environ.get("VENTUREOS_ENABLE_LIVE_ADK") == "1"
MODEL_ID = os.environ.get("VENTUREOS_MODEL", "gemini-3.5-flash-lite")
SKIP_REASON = "Live ADK evaluations L-01..L-06 require explicit founder authorization (VENTUREOS_ENABLE_LIVE_ADK=1)."

_LEDGER = BudgetLedger(
    BudgetConfig(
        global_token_cap=50000,
        reserved_critic_tokens=15000,
        team_token_caps={
            "executive": 8000,
            "research": 15000,
            "document": 12000,
            "critic": 15000,
        },
        default_agent_token_cap=15000,
    )
)

_CURATED_SOURCE = CuratedSource(
    source_id="SRC-ENDCAP-001",
    title="Endcap XR Pilot Brief",
    content=(
        "Endcap XR is an extended reality (XR) spatial computing platform for grocery "
        "and retail endcap merchandising. It targets a Q2 pilot across 10 stores. "
        "Known risk: headset battery life under 90 minutes. Retail conversion lift "
        "and total addressable market size are currently UNKNOWN and require validation."
    ),
)

_SHARED: dict = {}


def _call_gemini(team: str, role: str, prompt: str) -> tuple[str, int, int, int]:
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        pytest.fail("GEMINI_API_KEY is not set in environment.")

    client = genai.Client(api_key=api_key)
    t0 = time.perf_counter()
    resp = client.models.generate_content(model=MODEL_ID, contents=prompt)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    text = (resp.text or "").strip()
    usage = getattr(resp, "usage_metadata", None)
    in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
    _LEDGER.charge(team, role, in_tok + out_tok)
    return text, in_tok, out_tok, latency_ms


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l01_gemini_connectivity_and_structured_response() -> None:
    text, in_tok, out_tok, ms = _call_gemini(
        "executive",
        "executive_director",
        'Return ONLY valid JSON: {"status": "ok", "model": "ready"}',
    )
    cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(cleaned)
    assert data.get("status") == "ok"
    print(f"\n[L-01] model={MODEL_ID} in={in_tok} out={out_tok} latency_ms={ms}")


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l02_executive_to_research_planner_delegation() -> None:
    ctx = build_role_context(
        "executive_director",
        "Decompose Endcap XR opportunity validation into 3 concise research questions. Return JSON array of strings.",
        [_CURATED_SOURCE.content],
        token_limit=500,
    )
    text, in_tok, out_tok, ms = _call_gemini("executive", "executive_director", ctx.text)
    assert len(text) > 10
    _SHARED["research_questions"] = text
    print(f"\n[L-02] in={in_tok} out={out_tok} latency_ms={ms}\n{text[:400]}")


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l03_research_specialist_execution() -> None:
    ctx = build_role_context(
        "researcher",
        "Extract supported facts vs UNKNOWN items strictly from the data. Never invent market size or revenue. Cite SRC-ENDCAP-001.",
        [_CURATED_SOURCE.content],
        token_limit=600,
    )
    text, in_tok, out_tok, ms = _call_gemini("research", "market_researcher", ctx.text)
    assert "UNKNOWN" in text.upper()
    _SHARED["research_findings"] = text
    print(f"\n[L-03] in={in_tok} out={out_tok} latency_ms={ms}\n{text[:400]}")


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l04_document_drafting_from_evidence() -> None:
    findings = _SHARED.get("research_findings", _CURATED_SOURCE.content)
    prompt = (
        "Draft a concise, grounded `02_Opportunity_and_Validation.md` in Markdown with headings "
        "`# 02 Opportunity and Validation`, `## Verified/Provided Facts`, `## Known Risks`, and "
        "`## Open Unknowns`. Use CIT-001 for SRC-ENDCAP-001 and keep unsourced claims labeled UNKNOWN. "
        "Do NOT invent any dollar figures or market sizes.\n\nFindings:\n" + findings
    )
    text, in_tok, out_tok, ms = _call_gemini("document", "strategy_writer", prompt)
    assert "#" in text and "##" in text
    _SHARED["draft"] = text
    out_path = Path("scratch_m004_live") / "02_Opportunity_and_Validation.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print(f"\n[L-04] in={in_tok} out={out_tok} latency_ms={ms} saved={out_path}")


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l05_independent_critic_review() -> None:
    draft = _SHARED.get("draft", "")
    ctx = build_role_context(
        "critic_orchestrator",
        "Independently compare the draft against SRC-ENDCAP-001. Flag any fabricated numbers or missing battery-life risk. Reply concisely with VERDICT: PASS or REVISE.",
        [f"SOURCE: {_CURATED_SOURCE.content}", f"DRAFT: {draft}"],
        token_limit=1200,
    )
    text, in_tok, out_tok, ms = _call_gemini("critic", "critic_orchestrator", ctx.text)
    assert "VERDICT" in text.upper() or "PASS" in text.upper() or "REVISE" in text.upper()
    print(f"\n[L-05] in={in_tok} out={out_tok} latency_ms={ms}\n{text[:400]}")


@pytest.mark.skipif(not LIVE_ENABLED, reason=SKIP_REASON)
def test_l06_end_to_end_pilot_and_benchmark() -> None:
    draft = _SHARED.get("draft", "# 02 Opportunity and Validation\n## Open Unknowns\nUNKNOWN\n")
    baseline = "# 02 Opportunity and Validation\n## Evidence\n- CIT-001\n- UNKNOWN\n"
    live_score = score_opportunity_doc("live_gemini_3_5_flash_lite", draft, defect_count=0)
    base_score = score_opportunity_doc("deterministic_baseline", baseline, defect_count=0)
    print(
        f"\n[L-06] live_score={live_score.composite_score} vs baseline={base_score.composite_score} "
        f"| total_tokens_used={_LEDGER.global_used}"
    )
    assert live_score.has_required_headings is True
