# PocketForge Comprehensive Audit

Audit date: 2026-11-28. Auditor: independent hostile-testing pass (principal architect / AppSec / QA / DevOps roles).
Repository: `kitkit60/pocketforge`, local `/home/tamim/Projects/pocketforge`.
Baseline: `main` at `8bfa3f3`, clean working tree, `origin/main` in sync.
Recovery checkpoint: `/home/tamim/.hermes/cache/scratch/pocketforge-checkpoint-20261128-214146`
(includes a full `git bundle` of all refs). No reset, clean, force-push or destructive DB operation was used.

## Scope and method

Every tracked source file, test, workflow, document, frontend asset and configuration file was read. Claims in
`POCKETFORGE_COMPLETION_REPORT.md` were treated as unverified. Behaviour was probed with `TestClient`, with a real
Chromium browser, with a real local Ollama endpoint, and in a fresh Python 3.10 virtual environment. Hosted
inference was exercised only against deterministic local mock transports — no real paid or unauthorised provider
was contacted.

## Original state (independently established)

- Python 3.14.9 in the working environment; latest allowed dependency versions in a clean Python 3.10 venv.
- `python3 -m unittest discover -s tests -v` → 21 tests, OK (baseline).
- Ollama reachable at `127.0.0.1:11434/v1/models` (HTTP 200); models `qwen3.5:0.8b`, `qwen3.5:0.8b-64k`, `qwen3.5:4b`.
- `gh auth status`: authenticated as `kitkit60`, scopes include `repo`, `workflow`.
- No secret-like strings in tracked source; `.gitignore` excludes `.env`, `state.json`, data dirs, bytecode.
- Previous completion report claimed 11/12 targets verified, hosted blocked by credential boundary. That claim was
  not accepted at face value — independent testing found defects it did not cover.

## Feature inventory and status

Full per-feature disposition with evidence is in `FEATURE_VERIFICATION_MATRIX.md`. Summary:

| Area | Status before | Status after this audit |
|---|---|---|
| Workspace CRUD / path containment | Implemented, verified | Implemented, verified + hardened |
| File save integrity | Implemented, unverified for interruption | Atomic write added, verified |
| Model catalog (6 profiles) | Verified | Verified |
| Task routing | Verified | Verified |
| On-demand load / LRU / budget | Verified | Verified + concurrency fixed |
| Local inference (Ollama OpenAI-compatible) | Verified with real model | Re-verified with real model |
| Standalone llama.cpp binary | Not available | BLOCKED — binary not installed |
| Hosted inference | Mock only | Mock only; real provider NOT VERIFIED |
| Privacy consent gate | Verified | Verified |
| Auth token | Verified | Verified on all `/api` routes |
| Browser UI desktop/mobile | Verified | Re-verified; XSS fixed |
| Export/import, streaming, retries, rate limiting, multi-user | Not implemented | Not implemented (documented) |

## Defects discovered (independent of the previous report)

Severity uses P0 (data loss / RCE / total failure), P1 (major function or security issue), P2 (significant
reliability/usability/performance), P3 (polish).

| ID | Severity | Defect | Root cause | Fix |
|---|---|---|---|---|
| PF-01 | P1 | Stored XSS: malicious filename rendered as live HTML in the file dropdown | `static/index.html` built `<option>` via `innerHTML` from server-provided filenames | External, CSP-safe `app.js`; DOM APIs + `textContent`; response CSP |
| PF-02 | P1 | Reflected XSS path: server error `detail` (containing attacker-controlled workspace name) inserted with `innerHTML` in the UI catch handler | Same `innerHTML` sink | All dynamic UI text now uses `textContent` |
| PF-03 | P1 | Malformed provider JSON produced HTTP 500 with an unhandled exception | `r.json()` and `data.get(...)` unguarded; main did not catch `ValueError`/`TypeError` | Adapter validation + broadened error translation → HTTP 502 with useful message |
| PF-04 | P1 | Hosted runtime's `httpx.Client` never closed — one socket/client leaked per hosted request | `factory.hosted()` created a per-request runtime, no `finally: close()` | `try/finally` closes hosted runtime; regression test counts close calls |
| PF-05 | P2 | Resource-manager global lock held during network model load; `/api/health` and cancellation blocked | `loader()` called inside `with self._lock` | Lock released during I/O; condition-variable coalescing; cancel during load handled |
| PF-06 | P2 | Interrupted file write could truncate an existing file | Direct `path.write_text()` | Unique temp file in same directory + `os.replace`; failure cleanup |
| PF-07 | P2 | No request size limits; multi-megabyte file bodies accepted | No pydantic length bounds, no Content-Length middleware | `Field(max_length=...)`, 2 MiB request cap → 413 |
| PF-08 | P2 | No context-window guard: oversized prompt + generation silently sent downstream | Only `max_tokens` was clamped | Estimated context checked against profile limit → 400 with actionable message |
| PF-09 | P2 | 429 provider errors discarded `Retry-After` and gave opaque text | Raw `HTTPStatusError` propagated | Translated to "rate limited (429); retry after N" in 502 detail; no automatic retry (avoids duplicate work) |
| PF-10 | P2 | Missing CSP / clickjacking / MIME-snapshot headers | Static HTML served with defaults | CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy on HTML responses |
| PF-11 | P2 | Unlabelled form controls and no double-submit guard | Original compact UI omitted labels/state | Labels for all controls, 44px touch targets, `aria-live`, disabled-while-running button |
| PF-12 | P3 | `state.json` could leave a stray `.tmp` file after a failed save | No cleanup in `JsonStore.save` | `try/finally` cleanup |
| PF-13 | P3 | Six unused imports (dead code) | Accumulated during earlier edits | Removed; CI now enforces F-rule cleanliness |

Confirmed **not** defects after probing: symlink escape (rejected by `safe_join`), null bytes (rejected),
absolute paths (rejected), token comparison (`hmac.compare_digest`), auth coverage on every `/api` route,
corrupt `state.json` recovery, local-only hosted-profile rejection, no API keys in `/api/health`.

## Real-world user journey findings

- Beginner path works: create workspace → save file → reload → data survives (verified in browser).
- A user with no runtime gets a clear error instead of a silent failure (`local runtime not configured …`).
- Reasoning models can spend the token budget thinking; 256 tokens returned empty text with real Ollama, 1024
  returned `"OK"`. Documented in README; not a code defect.
- Cancellation remains best-effort for an HTTP request already in flight (documented limitation). Loading is now
  cancellable, which was previously not true.
- Export/import and workspace deletion do not exist. The product never promised them; recorded as missing features.
- Binding to `0.0.0.0` for phone access with no API token exposes all workspaces on the LAN; documented as an
  operator responsibility, not silently changed.

## Verification performed

- 48/48 tests pass (`python3 -m unittest discover -s tests -v`) locally and in a clean Python 3.10 venv.
- Pre-fix probes captured real failures: reflected detail `'workspace not found: <img src=x onerror=alert(1)>'`;
  browser alert `2` with one live `<img>` in `#file`; HTTP 500 on malformed provider JSON; hosted `close()` called 0 times.
- Post-fix browser: `#file` HTML contains escaped `&lt;img …&gt;`, 0 injected images, no alert, 3 MB body → 413.
- Real Ollama task: `runtime=llama.cpp`, `profile_id=tiny-q4`, latency 24121 ms, text `"OK"` with 1024 tokens.
- Dependency status: `pip check` clean; `pip-audit` → "No known vulnerabilities found"; Bandit → 0 issues after
  documenting intentional best-effort cleanup; Ruff (isolated E4/E7/E9/F) → clean after removing unused imports.

## Limitations and boundaries

- Real hosted provider inference: NOT VERIFIED (no authorised free credential; rule 8 forbids paid services).
- Standalone `llama-server`/GGUF binary: NOT VERIFIED (binary not installed).
- Physical 2/4/8/16 GB hardware tests: not performed; budget simulation only (see performance audit).
- Mutation testing and Hypothesis property testing: tools not available in the offline toolchain; a 400-case
  stdlib-random path fuzz was used instead. Coverage percentage was not treated as correctness evidence.
- The previous completion report's "17/17 HTTP E2E" script is not present in the repository and could not be
  re-executed; its claims were independently reproduced where still applicable.

## Final assessment

**CONDITIONALLY READY.** Core workflows, security boundaries, file integrity, local inference and installation are
verified with evidence. Remaining conditions are external (real hosted provider and standalone llama.cpp) or
explicitly documented non-blocking limitations (no streaming, no retries, no export/import, best-effort
in-flight cancellation). No P0 or P1 defect remains known after the fixes above.
