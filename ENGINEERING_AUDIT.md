# PocketForge — Engineering Audit

Baseline commit `8bfa3f304a0b8bb4e35392d72243c4331cf25767` plus substantial preserved uncommitted hardening work (checkpoint: `pocketforge-uncommitted-checkpoint.tar.gz`, SHA256 `9f9bf71957e81941f2aeaa801a49158029e02499d7d1ba7d5f8ad606a4e5fcdc`). Audit 2026-11-29.

## Feature inventory

| Feature | Implementation | Verification | Classification |
|---|---|---|---|
| FastAPI app + static mobile-first UI | `app/main.py`, `static/` | real uvicorn server + browser at 390×844 | IMPLEMENTED_AND_VERIFIED |
| Workspace CRUD, path containment | `app/workspaces.py`, `app/security.py` | 400-path fuzz, symlink/null-byte tests, live traversal probes | IMPLEMENTED_AND_VERIFIED |
| Atomic file/state writes | `app/workspaces.py`, `app/store.py` | failure-injection tests | IMPLEMENTED_AND_VERIFIED |
| Model catalog + task routing | `app/registry.py`, `app/router.py` | unit tests | IMPLEMENTED_AND_VERIFIED |
| On-demand lifecycle, memory budget, LRU | `app/resources.py` | concurrency tests + budget-race regression | IMPLEMENTED_AND_VERIFIED (after fix) |
| Local OpenAI-compatible adapter | `app/runtimes.py` | mocked provider tests; prior real Ollama run documented, not reproduced here | IMPLEMENTED_AND_VERIFIED (mock); REAL_OLLAMA_UNVERIFIED_IN_THIS_AUDIT |
| Hosted adapter, privacy gate | `app/runtimes.py`, `app/main.py` | synthetic server tests, no real provider | IMPLEMENTED_BUT_UNVERIFIED_WITH_REAL_PROVIDER |
| Optional bearer-token API auth | `app/main.py` | 401 test + live server probe | IMPLEMENTED_AND_VERIFIED (single shared token) |
| CSP/security headers, body caps, input limits | `app/main.py` | browser + HTTP probes | IMPLEMENTED_AND_VERIFIED |
| Provider failure translation, no automatic retry | `app/runtimes.py` | status-code/malformed-response tests | IMPLEMENTED_AND_VERIFIED |
| Cancellation of in-flight generation | `app/resources.py` | load cancellation tested; generation cancellation NOT implemented | PARTIALLY_IMPLEMENTED |

## Confirmed defects and repairs

1. **PF-1 (high, resource):** concurrent loads of different profiles could both pass the budget check while the lock was released during loading, exceeding the configured memory cap. Probe reproduced 200 MB loaded under a 150 MB budget. Fixed by reserving in-flight profile memory (`_loading_profiles`, `_reserved()`) and rejecting loads that would exceed budget/max_loaded. Regression: `test_concurrent_loads_cannot_exceed_memory_budget`; mutation test killed.
2. **PF-2 (low):** pre-existing adversarial test file contained four `E701` style violations that would fail the configured CI lint step. Rewritten as multi-line loops; no behaviour change.
3. Previously uncommitted hardening (security headers, 2 MiB body cap, Pydantic field limits, context-window check, atomic workspace writes, provider response validation, hosted client cleanup, load coalescing) was preserved verbatim and included in the release commit.

## Non-defects / accepted design

- The app does not execute generated code, so there is no code-execution sandbox to audit; it is an editor + inference client. No container isolation is used or claimed.
- There are no per-user accounts: one optional token protects all workspaces. This is documented as a single-user/local design, not multi-tenant isolation.
- No network calls occur unless a runtime URL is configured; the app binds to 127.0.0.1 by default.

## Known limitations

No multi-user/tenant isolation; no sandbox for executing generated code; generation already in flight is not cancelled; model memory figures are estimates; hosted provider integration is unverified with a real credential; standalone llama.cpp binary not tested here.
