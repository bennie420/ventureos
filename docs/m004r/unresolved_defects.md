# VentureOS M004-R — Unresolved Defects & Honest Limitations

Nothing below is masked or marked `PASS`.

## Environment / Local-Model Limitations (Honest Findings)

1. **Ollama `0.40.26` Host Inference Hang Across All Probed Models (Open — Infrastructure/Backend):**
   - `ollama list` confirms `gemma4:12b` (`8.0 GB`), `qwen2.5:7b` (`4.7 GB`), `hermes3:8b` (`4.7 GB`), `qwen2.5:3b` (`1.9 GB`), and `phi4-mini:latest` (`2.5 GB`) are installed, and `/api/tags` + `/api/version` (`0.40.26`) respond cleanly (`LOCAL-01` **PASS**).
   - Host GPU hardware: **`Intel(R) Arc(TM) A770 Graphics`** + **`AMD Radeon(TM) Graphics`** (`nvidia-smi` unavailable). `ollama ps` remained **empty** throughout every probe.
   - Raw `POST http://localhost:11434/api/chat` (`"Reply OK"`, `num_ctx=4096`) timed out on **all 5 models**: `gemma4:12b` (`105,451 ms`), `qwen2.5:7b` (`47,359 ms`), `hermes3:8b` (`46,035 ms`), `qwen2.5:3b` (`45,012 ms`), `phi4-mini:latest` (`45,015 ms`).
   - This proves the failure is an **Ollama daemon/runner backend initialization hang** (not a `gemma4:12b`-only VRAM limit). The user's Ollama daemon was not killed/restarted.
   - Consequently, `LOCAL-02` and `LOCAL-03` **FAILED** on timeout, `LOCAL-04..LOCAL-09` remain **BLOCKED**, and `LOCAL-10` **PASSED** (`24.43s`).
   - **Remediation options:** (a) Inspect `%LOCALAPPDATA%\Ollama\server.log`, restart Ollama, and verify Intel Arc A770 Vulkan vs CPU (`OLLAMA_NUM_GPU=0`), then re-run `evals/test_m004_live.py` with `VENTUREOS_OLLAMA_MODEL`, or (b) separately authorize cloud Gemini (`OD-05`).

## Architectural / Scope Items Deferred Outside M004-R

2. **PDF Text Extraction Not Yet Wired (`DEF-09` honest deferral):**
   - `.pdf` uploads are now honestly marked `EXTRACTION_REQUIRED` instead of falsely marked `INGESTED` and classified from filename alone. Full PDF OCR/parser ingestion remains a future milestone item.

3. **Phases 4–7 Full Content Generation Outside M004-R:**
   - `SkillRegistry.activation_phases` and `PHASE_CORE_ARTIFACTS` cover `phase_0..phase_3`. Phases 4–7 remain intentionally out of scope for M004-R (no M005+ work performed).

4. **`original_skill_snapshot/scripts/check_packet.py` Contract Drift (`DEF-11` wrapper mitigation):**
   - Snapshot script remains immutable (58-file SHA-256 unchanged). `packet_checker.py` supplements it via `validate_packet_supplemental()` checking `appendices/E_Citation_Packet.md`, `99_Open_Items_Summary.md`, and canonical `01_Executive_Brief.md` dashboard labels. Founder ratification of any versioned snapshot addendum remains an open decision (`VOS-012`).

5. **Token Usage Availability on Non-Reporting Backends:**
   - `adk_workflow.py:_invoke_llm_node()` currently reads `None` for ADK session-level token counts in `UsageLogger.record()` (honestly recorded as `None` — never fabricated). Wiring ADK `after_model_callback` `llm_response.usage_metadata` directly into `UsageLogger` is a clean follow-up enhancement for live cost tracking.

6. **Windows Suite Runtime & Global Pytest Plugins:**
   - Full 64-test suite takes `502.07s` (~8m22s) on Windows due to per-test SQLite WAL disk syncs and ADK session DB setup; bare `pytest` without `-p no:logfire -p no:playwright -p no:Faker` incurs extra global plugin load latency on this machine.
