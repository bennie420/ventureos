# VentureOS M004-R — Local Ollama Evaluation Report (`gemma4:12b`)

- **Suite:** `evals/test_m004_live.py` (rewritten to invoke real ADK 2.17.1 `App`/`Runner` + `BlackboardDB` + `SqliteSessionService`)
- **Runtime Mode:** `RuntimeMode.ADK_LOCAL_OLLAMA` (`ollama_chat/gemma4:12b`, `http://localhost:11434`, `max_concurrency=1`, `num_ctx=12288`, `timeout_s=120`)
- **Cloud Gemini Status:** **DISABLED** (`ADK_CLOUD_GEMINI` unconditionally raises `PermissionError`; zero cloud calls made)

## Host Hardware / Runtime Observation

- `ollama list` confirmed `gemma4:12b` (ID `6114515d63c1`, `8.0 GB`) is installed locally.
- `nvidia-smi` is **not available/recognized** on this host (`CommandNotFoundException`).
- `ollama ps` remained **empty** (`NAME ID SIZE PROCESSOR CONTEXT RUNNER UNTIL`) before, during, and after evaluation attempts.
- **Direct raw Ollama probe:** `POST http://localhost:11434/api/chat` (`{"model":"gemma4:12b","messages":[{"role":"user","content":"Reply OK"}],"stream":false,"options":{"num_ctx":4096}}`) timed out with **`ERR ms=105451 msg=The operation has timed out`**.

## Honest `LOCAL-01..LOCAL-10` Results

| ID | Check | Status | Honest Evidence / Root Cause |
| :--- | :--- | :--- | :--- |
| `LOCAL-01` | Ollama `/api/tags` reachability (`>=15s`), `gemma4:12b` present, `ADK_CLOUD_GEMINI` disabled | **PASS** | Passed immediately in initial run. |
| `LOCAL-02` | Single ADK `mode="task"` structured Pydantic `output_schema` call via `LiteLlm` | **FAIL** | Local `gemma4:12b` inference timed out (consistent with direct `/api/chat` timeout at `105,451 ms`). |
| `LOCAL-03` | Tier 1 Executive planner-only delegation via `gemma4:12b` | **FAIL** | Local `gemma4:12b` inference timed out. |
| `LOCAL-04` | Tier 2 Research specialist no-fabrication / `UNKNOWN` discipline | **BLOCKED** | Halted (`task-324` canceled after `LOCAL-02`/`03` timeouts and direct `/api/chat` `105s` timeout) to avoid hanging 15+ min on unresponsive inference. |
| `LOCAL-05` | Tier 3 Report structure prep (`[PENDING_EVIDENCE]` placeholders) | **BLOCKED** | Same root cause (`gemma4:12b` inference timeout). |
| `LOCAL-06` | Tier 3 Writer grounded Endcap XR draft | **BLOCKED** | Same root cause (`gemma4:12b` inference timeout). |
| `LOCAL-07` | Independent Tier 4 Critic detects fabricated `$99B TAM` | **BLOCKED** | Same root cause (`gemma4:12b` inference timeout). |
| `LOCAL-08` | Targeted remediation changes artifact SHA-256 | **BLOCKED** | Same root cause (`gemma4:12b` inference timeout). |
| `LOCAL-09` | Full end-to-end ADK `Workflow` + `BlackboardDB` on `gemma4:12b` | **BLOCKED** | Same root cause (`gemma4:12b` inference timeout). |
| `LOCAL-10` | Deterministic gate rejects spoofed raw `"PASS"` & `UsageLogger` stores `None` for missing tokens | **PASS** | Executed standalone: **`1 passed in 24.43s`** (`spoof_blocked: true`, `missing_tokens_honestly_none: true`). |

## Honest Conclusion

- **Zero silent cloud fallback occurred.**
- The ADK 2.17.1 + `LiteLlm` + `BlackboardDB` wiring is fully implemented and verified offline (`64/64` deterministic suite).
- Live local inference on this machine is currently blocked by **`gemma4:12b` (`8.0 GB`) cold-load/inference timeouts** without detected GPU offload (`nvidia-smi` missing).
- **Recommended next steps for founder review (`OD-05`):**
  1. Re-run `evals/test_m004_live.py` with a smaller installed model (e.g. `VENTUREOS_OLLAMA_MODEL=ollama_chat/phi4-mini` or `ollama_chat/qwen2.5:7b`) on this host, OR
  2. Enable GPU acceleration / increase host timeout for `gemma4:12b`, OR
  3. Explicitly authorize a bounded cloud Gemini test gate.
