# Performance and Resource Audit

Date: 2026-11-28. All numbers below are from synthetic local probes on the HP Pavilion / Zorin OS host, not
from physical 2/4/8/16 GB machines and not from a production workload. Probe script:
`/home/tamim/.hermes/cache/scratch/pf_perf.py` (kept outside the repository).

## Measured local results

| Metric | Result |
|---|---|
| `create_app()` cold construction | 13.08 ms |
| `GET /api/health` latency, 50 requests | median 3.398 ms, p95 6.203 ms (in-process TestClient) |
| File write, 200 KB × 50 via API | 296.5 ms total, 5.93 ms/op (now atomic write) |
| Mock task API call × 50 | 239.5 ms total |
| Memory after 200 mock tasks (tracemalloc) | current 578.9 KB, peak 1155.3 KB — no unbounded growth observed |
| Budget simulation 512 / 2048 / 4096 / 8192 MB | load bookkeeping 0.071 / 0.063 / 0.058 / 0.057 ms; used estimate 358 / 1433 / 2867 / 5734 MB |
| Real Ollama `qwen3.5:0.8b` task, 1024 max_tokens | 24121 ms end-to-end, text `"OK"` |
| Real Ollama task, 256 max_tokens | 36656 ms, empty text (reasoning tokens consumed the budget) |

The 256-token empty output is a model-behaviour characteristic, not a memory or API failure; documented in README.

## Resource behaviour verified

- Nothing is loaded at startup; `ResourceManager` starts empty.
- Profiles whose estimated memory exceeds `POCKETFORGE_MEMORY_BUDGET_MB` are refused before any loader call.
- LRU eviction keeps `used_mb_est` within budget and `max_loaded` at 2; unloading calls `close()` on handles.
- Model loading no longer holds the global lock: status/cancel remain responsive during a 5 s blocked load.
- Concurrent loads of the same profile are coalesced (one loader invocation for four threads).
- A cancel during loading discards the handle instead of leaving a loaded entry.
- Hosted runtimes are closed after each task, so repeated hosted use does not accumulate HTTP clients.

## Hardware profiles

Physical 2/4/8/16 GB tests were **not** performed. Budget values 512–8192 MB were used as a proxy for the
`POCKETFORGE_MEMORY_BUDGET_MB` setting, which is the mechanism the app actually uses to protect low-resource
devices. CPU-only operation is inherent: inference is delegated to an external OpenAI-compatible endpoint, so the
Python server itself does no tensor computation. Startup and request numbers therefore reflect server overhead only.

Not measured: real RSS of external inference processes, disk-full behaviour, slow-disk behaviour, sustained
multi-user concurrency, model loading time for an actual GGUF. These remain unverified.

## Failure-injection coverage

- Provider 401/403/404/413/429/500/503 → HTTP 502 with useful detail; 429 exposes `Retry-After`.
- Malformed JSON, non-object JSON, missing choices, empty output → no 500, no leak.
- Interrupted file write → original file preserved, temp file removed.
- Corrupt `state.json` → falls back to `{"jobs": []}`.
- 3 MB request → 413 before body processing.
- 12 concurrent task requests → 12 job records (no lost updates).

## Assessment

Server-side overhead is small and stable, with no observed leak over 200 requests. The dominant latency is external
inference (seconds), which is expected. The product is plausible for modest hardware provided the user selects a
small profile and keeps the memory budget at or below available RAM; this is a design-level conclusion, not a
physical hardware certification.
