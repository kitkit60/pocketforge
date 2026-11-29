# PocketForge Feature Verification Matrix

Statuses: **Implemented and independently verified**, **Implemented but inadequately tested**, **Partially
implemented**, **Broken**, **Missing**, **Blocked by external dependency**, **Not applicable**.
A test that could not run is never recorded as PASS.

| # | Feature / promise | Status | Evidence (command / observation) |
|---|---|---|---|
| 1 | FastAPI app starts, `/` serves UI | Implemented and independently verified | `create_app().title == 'PocketForge'`, 7 routes; browser loaded `/` at 780px and 390px; HTTP 200 |
| 2 | Runtime status and profile listing | Implemented and independently verified | `GET /api/health` pills rendered in browser; `GET /api/profiles` returns 6 profiles; unit tests |
| 3 | Workspace create/list/info | Implemented and independently verified | `POST /api/workspaces` → 201; `GET /api/workspaces` lists `demo`; browser **New** flow |
| 4 | File create/edit/save/read/delete via API | Implemented and independently verified | `PUT`/`GET`/`DELETE /api/workspaces/demo/file` 200/200/200; browser save → reload → content persisted |
| 5 | File write integrity on interruption | Implemented but inadequately tested (fix verified) | New regression test patches `os.replace` to fail: original content intact, no `.pf-tmp` left |
| 6 | Path containment / traversal / symlink / null byte | Implemented and independently verified | 400 on `../../escape.txt`; `SecurityError` on symlink, null byte, absolute path; 400-case fuzz |
| 7 | Unicode filenames | Implemented and independently verified | `নাম-🚀.txt` write/read roundtrip in `test_unicode_filename_roundtrip` |
| 8 | Model catalog: 0.5B/1B/3B, Q4/Q5, context/caps/memory | Implemented and independently verified | `list_profiles()` → 6 entries; registry tests assert quantizations and params |
| 9 | Task routing: 5 task types, smallest suitable profile | Implemented and independently verified | `choose("classification").params_b == 0.5`, `choose("reasoning").params_b == 3.0`; API test `profile_id=tiny-q4` |
| 10 | User model override | Implemented and independently verified | `model_id="mid-q5"` returns that profile; unknown id → 400 |
| 11 | On-demand load, LRU eviction, memory budget | Implemented and independently verified | Resource tests: oversize rejected, LRU unloads oldest, unload frees; new concurrency tests |
| 12 | Resource status not blocked by slow load | Implemented and independently verified | `test_status_not_blocked_during_slow_load`: status returned in <1s while loader blocked 5s |
| 13 | Cancel queued/loaded model | Implemented and independently verified | Legacy test + new `test_cancel_during_load_prevents_loaded_entry` |
| 14 | Cancel an HTTP generation already in flight | Partially implemented | Best effort only; documented in README. No socket kill. NOT a pass for full cancellation |
| 15 | Local inference via Ollama OpenAI-compatible endpoint | Implemented and independently verified | Real `qwen3.5:0.8b` at `127.0.0.1:11434/v1`: HTTP 200, `runtime=llama.cpp`, text `"OK"`, 24121 ms at 1024 tokens |
| 16 | Standalone llama.cpp `llama-server` + GGUF | Blocked by external dependency | No binary/GGUF installed; adapter verified via Ollama and mock only |
| 17 | Hosted OpenAI-compatible inference, keys server-side | Partially implemented | Mock transports: header `Bearer synthetic-key`, key absent from `/api/health`; real provider NOT VERIFIED |
| 18 | Hosted consent gate for workspace source | Implemented and independently verified | 403 without `allow_escalation`, 200 with it; no hosted runtime used on 403 |
| 19 | Local-only mode refuses hosted | Implemented and independently verified | 400 with `local-only` in detail; factory not invoked |
| 20 | Bearer token protection on `/api` | Implemented and independently verified | All 5 sampled routes 401 without token; 200 with correct token; `hmac.compare_digest` |
| 21 | Provider error translation (401/403/404/413/429/500/503) | Implemented and independently verified | 7 status codes → 502 with useful detail; 429 includes `retry after 7` |
| 22 | Malformed provider output handling | Implemented and independently verified | invalid JSON / non-object / missing choices / empty output all covered; no 500 |
| 23 | Hosted client cleanup | Implemented and independently verified | `test_hosted_client_is_closed_after_task`: exactly 1 close call |
| 24 | Request size limits | Implemented and independently verified | 3 MB PUT → 413 via curl and regression test; 1 MB+ file content rejected by pydantic |
| 25 | Context window guard | Implemented and independently verified | 9000-word prompt → 400 with context detail |
| 26 | Job telemetry (last 50, no prompts) | Implemented and independently verified | `GET /api/status` returns jobs; 12 concurrent tasks → 12 job records; no source text stored |
| 27 | Observability: load time, latency, est memory | Implemented but inadequately tested | Fields asserted in legacy tests; memory figures are estimates, not measured RSS |
| 28 | Browser UI desktop (780px) | Implemented and independently verified | Real browser: 0 overflow, controls functional |
| 29 | Browser UI mobile (390×844) | Implemented and independently verified | 0 overflowing elements, six 44px buttons, all labels present |
| 30 | XSS safety in UI rendering | Implemented and independently verified | Pre-fix browser alert fired; post-fix escaped text, 0 injected images; CSP headers present |
| 31 | Double-submit protection | Implemented and independently verified | Two rapid clicks: button disabled during run, re-enabled after, single failure result |
| 32 | Keyboard/focus accessibility | Implemented but inadequately tested | Labels and `:focus-visible` added; full WCAG 2.2 AA audit not performed |
| 33 | Data persistence across app restart/reinstall | Implemented and independently verified | New `WorkspaceManager` instance reads same data dir; browser reload persisted file |
| 34 | Backup/restore, export/import | Missing | No API or UI exists; not promised in README |
| 35 | Workspace deletion | Missing | Only file deletion exists; not promised |
| 36 | Streaming responses | Missing | API returns a single JSON result; documented as limitation |
| 37 | Automatic retry / Retry-After honouring | Partially implemented | 429 message includes Retry-After; no automatic retry by design (avoids duplicate work) |
| 38 | Rate limiting / brute-force protection | Missing | No per-IP limiter; default bind is 127.0.0.1; documented in security audit |
| 39 | Model download / removal | Not applicable | App never downloads GGUF files; model management is external to PocketForge |
| 40 | Multi-user accounts / sandbox for generated code | Not applicable | Explicitly out of scope in README "Honest limits" |
| 41 | CI on 3.11/3.12/3.13/3.14 | Implemented but inadequately tested | Workflow updated; remote result pending push (local import/test verified) |
| 42 | Installation from clean environment | Implemented and independently verified | Fresh Python 3.10 venv, `pip check` clean, 48/48 tests OK, import smoke 7 routes |
