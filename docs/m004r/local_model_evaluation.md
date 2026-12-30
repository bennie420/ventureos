# VentureOS M004-R — Local Ollama Evaluation Report

- **Suite:** `evals/test_m004_live.py` (invokes real ADK 2.17.1 `App`/`Runner` + `BlackboardDB` + `SqliteSessionService`; supports `VENTUREOS_OLLAMA_MODEL` override)
- **Ollama Endpoint:** `http://localhost:11434` (`ollama` v`0.40.26`, `PID 51456`, started `11:01:37 AM`, `66.6 MB` RAM)
- **Cloud Gemini Status:** **DISABLED** (`ADK_CLOUD_GEMINI` unconditionally raises `PermissionError`; zero cloud calls made)

## Host Hardware / GPU Discovery

- `nvidia-smi` is not present on this host.
- `Win32_VideoController` detected:
  - **`Intel(R) Arc(TM) A770 Graphics`** (Driver `32.0.101.8974`; `Win32_VideoController.AdapterRAM` reports 32-bit-capped `4293918720` bytes)
  - **`AMD Radeon(TM) Graphics`** (Driver `32.0.21045.35002`, `536870912` bytes)
  - Virtual display adapters (`Playcast ShadowDisplay`, `Meta Virtual Monitor`, `Parsec Virtual Display Adapter`)
- `ollama ps` remained **empty** (`NAME ID SIZE PROCESSOR CONTEXT RUNNER UNTIL`) across every probe and eval attempt.

## Raw `POST http://localhost:11434/api/chat` Sequential Probes

Prompt: `"Reply OK"`, `num_ctx=4096`, `keep_alive="10m"` (45s timeout for alternative models; 60s request / 105s wall timeout for initial `gemma4:12b` probe):

| Model | Size | Probe Result | Observed Latency | `ollama ps` After Probe |
| :--- | :--- | :--- | :--- | :--- |
| `gemma4:12b` (`6114515d63c1`) | `8.0 GB` | **TIMEOUT** | `105,451 ms` | Empty |
| `qwen2.5:7b` (`845dbda0ea48`) | `4.7 GB` | **TIMEOUT** | `47,359 ms` | Empty |
| `hermes3:8b` (`4f6b83f30b62`) | `4.7 GB` | **TIMEOUT** | `46,035 ms` | Empty |
| `qwen2.5:3b` (`357c53fb659c`) | `1.9 GB` | **TIMEOUT** | `45,012 ms` | Empty |
| `phi4-mini:latest` (`78fad5d182a7`) | `2.5 GB` | **TIMEOUT** | `45,015 ms` | Empty |

**Root-Cause Conclusion:** This is **not** a `gemma4:12b`-only model-size/VRAM issue. Every tested model from `1.9 GB` (`qwen2.5:3b`) to `8.0 GB` (`gemma4:12b`) timed out before appearing in `ollama ps`, pointing to an **Ollama `0.40.26` runner/backend initialization hang on this host** (Intel Arc A770 / Vulkan / iGPU backend or stuck daemon state). The user's Ollama daemon was intentionally **not** killed or restarted.

## Honest `LOCAL-01..LOCAL-10` Results (`gemma4:12b` Run; Alternative Models Blocked at Probe)

| ID | Check | Status | Honest Evidence / Root Cause |
| :--- | :--- | :--- | :--- |
| `LOCAL-01` | Ollama `/api/tags` reachability (`>=15s`), `gemma4:12b` present, `ADK_CLOUD_GEMINI` disabled | **PASS** | Passed immediately. |
| `LOCAL-02` | Single ADK `mode="task"` structured Pydantic `output_schema` call via `LiteLlm` | **FAIL** | `gemma4:12b` inference timed out (all 5 models time out on raw `/api/chat`). |
| `LOCAL-03` | Tier 1 Executive planner-only delegation | **FAIL** | `gemma4:12b` inference timed out. |
| `LOCAL-04..LOCAL-09` | Research / Prep / Writer / Critic / Remediation / E2E ADK Workflow | **BLOCKED** | Halted because every installed model probed (`gemma4:12b`, `qwen2.5:7b`, `hermes3:8b`, `qwen2.5:3b`, `phi4-mini:latest`) timed out on raw `/api/chat`. |
| `LOCAL-10` | Deterministic gate rejects spoofed raw `"PASS"` & `UsageLogger` stores `None` for missing tokens | **PASS** | Executed standalone: **`1 passed in 24.43s`** (`spoof_blocked: true`, `missing_tokens_honestly_none: true`). |

## Actionable Next Steps (Founder / Host Operator)

1. Inspect `%LOCALAPPDATA%\Ollama\server.log` and restart the Ollama daemon cleanly.
2. Verify Intel Arc A770 GPU backend vs CPU-only runner (e.g. test `ollama run qwen2.5:3b "Reply OK"` interactively; compare Vulkan backend vs `OLLAMA_NUM_GPU=0`).
3. Once a local model responds quickly in `ollama ps`, re-run:
   `VENTUREOS_ENABLE_LOCAL_OLLAMA=1 VENTUREOS_OLLAMA_MODEL=ollama_chat/qwen2.5:7b pytest evals/test_m004_live.py -v`
4. Or, separately authorize a bounded cloud Gemini gate (`OD-05`).
