# VentureOS M004-R — Unresolved Defects & Honest Limitations

Nothing below is masked or marked `PASS`.

## Environment / Local-Model Limitations (Honest Findings)

1. **Local Ollama `gemma4:12b` Inference Timeout (Open — Infrastructure/Hardware):**
   - `ollama list` confirms `gemma4:12b` (`6114515d63c1`, `8.0 GB`) is installed and `/api/tags` responds cleanly (`LOCAL-01` **PASS**).
   - `nvidia-smi` is not present/recognized on this host, and `ollama ps` remained empty throughout execution.
   - A direct `POST http://localhost:11434/api/chat` (`num_ctx=4096`, prompt `"Reply OK"`) timed out after **`105,451 ms`**.
   - Consequently, `LOCAL-02` and `LOCAL-03` **FAILED** on timeout, and `LOCAL-04..LOCAL-09` were halted to avoid unproductive 15+ minute hangs (`BLOCKED_BY_LOCAL_OLLAMA_INFERENCE_TIMEOUT`).
   - **Remediation options:** (a) Enable GPU offload / increase available VRAM for `gemma4:12b`, (b) re-run `evals/test_m004_live.py` with a smaller installed model (e.g. `qwen2.5:7b` or `phi4-mini`), or (c) separately authorize cloud Gemini (`OD-05`).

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
