# PocketForge Security Audit

Date: 2026-11-28. Baseline OWASP Top 10 (2021) and API Security Top 10. All payloads were harmless and used only
against a disposable local server/data directory. No external system was attacked.

## Findings

### SEC-01 — Stored DOM XSS via workspace filename (P1, CWE-79)

- **Reproduction (pre-fix):** `PUT /api/workspaces/demo/file` with path `evil<img src=x onerror=alert(2)>.txt`,
  then open `/` in Chromium. Observed browser alert with message `2`; DOM contained
  `<option>evil<img src="x" onerror="alert(2)">.txt</option>` and `querySelectorAll('#file img').length === 1`.
- **Impact:** Arbitrary JavaScript in the origin of the app; can read the in-page API token field and call every
  `/api` route with the victim's browser context.
- **Remediation:** Removed all `innerHTML` sinks; dynamic values inserted with `document.createElement` +
  `textContent`/`replaceChildren`. Externalised JS so a strict CSP can be applied. Added CSP and clickjacking
  headers on HTML responses.
- **Verification:** After fix, same filename renders as `evil&lt;img …&gt;.txt`, 0 injected images, no alert.
  Regression tests `test_frontend_never_uses_innerhtml`, `test_csp_and_clickjacking_headers_present`,
  `test_malicious_filename_is_returned_as_data_not_executed`.

### SEC-02 — Reflected error detail reaching an innerHTML sink (P1, CWE-79)

- **Reproduction (pre-fix):** `GET /api/workspaces/<img src=x onerror=alert(1)>/file?path=x` returned
  `{"detail":"'workspace not found: <img src=x onerror=alert(1)>'"}`; the UI catch handler inserted
  `e.message` into `#result` with `innerHTML`.
- **Impact:** Same as SEC-01 when a user is induced to run a task against a crafted workspace name/file path.
- **Remediation:** All error display uses `textContent`; the API still returns JSON-escaped strings.
- **Verification:** Regression test asserts JSON content type and text content; browser shows plain failed message.

### SEC-03 — Unhandled malformed provider response → HTTP 500 (P1, CWE-703)

- **Reproduction (pre-fix):** Mock provider returning `text="NOT JSON"` or `[1,2,3]`; `POST /api/tasks/run`
  produced `500 Internal Server Error`.
- **Impact:** Unreliable error handling, possible traceback exposure depending on server config, no job record.
- **Remediation:** Adapters validate JSON shape and raise `RuntimeError`; API translates to 502 and records job.
- **Verification:** Regression tests for invalid JSON, non-object JSON, missing choices, empty output; all 502/200.

### SEC-04 — Per-request hosted HTTP client leak (P2, CWE-772)

- **Reproduction (pre-fix):** Tracking factory showed `close()` called 0 times after a successful hosted task.
- **Impact:** File-descriptor/socket exhaustion under repeated hosted use; resource exhaustion DoS on a long-lived server.
- **Remediation:** `try/finally: runtime.close()` around hosted generation.
- **Verification:** `test_hosted_client_is_closed_after_task` asserts exactly one close call.

### SEC-05 — Lock contention / cancellation denial (P2, CWE-833)

- **Reproduction (pre-fix):** A loader blocked 5 s while holding `ResourceManager._lock`; `status()` waited for it.
- **Impact:** Low-resource devices appear hung; cancel cannot be processed while a model is loading.
- **Remediation:** Lock released during loader I/O; condition variable coalesces duplicate loads; cancel during load
  discards the handle and raises `ResourceError`.
- **Verification:** Three concurrency regression tests (status responsiveness, cancel-during-load, load coalescing).

### SEC-06 — Non-atomic file write (P2, CWE-703)

- **Reproduction:** Pre-fix `path.write_text()` could truncate a file if interrupted.
- **Impact:** Silent user data loss — the highest-impact risk for a workspace product.
- **Remediation:** Write to unique temp file in the same directory, `os.replace` into place, cleanup on failure.
- **Verification:** `test_failed_write_does_not_corrupt_existing_file` patches `os.replace` to raise and confirms
  original content survives and no temp files remain.

### SEC-07 — Unbounded request bodies / fields (P2, CWE-400)

- **Reproduction (pre-fix):** 2 MB file body accepted with 200; no field length limits.
- **Impact:** Memory exhaustion on modest hardware; trivial DoS.
- **Remediation:** Pydantic `Field(max_length=...)` for file/prompt/path/name; 2 MiB request cap returns 413.
- **Verification:** 3 MB PUT → 413 (curl + test); oversized `content` → 422/413.

### SEC-08 — Missing browser hardening headers (P2)

- **Reproduction (pre-fix):** `/` served with no CSP, no `X-Frame-Options`, no `nosniff`.
- **Impact:** Clickjacking, MIME confusion, no second line of defence against injected script.
- **Remediation:** `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'
  data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'`,
  plus `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- **Verification:** Response header inspection via curl and regression test.

## Areas tested with no finding

- **Authentication:** `hmac.compare_digest`; all `/api` routes 401 without a valid token. Token never returned by
  any endpoint; `/api/health` exposes only booleans and model names.
- **Authorization / cross-workspace:** `safe_name` + `safe_join` confine every operation to one workspace directory;
  symlinks resolving outside are rejected. No multi-user accounts exist, so privilege escalation is not applicable.
- **Path handling:** `../`, absolute paths, null bytes, symlink escape rejected; literal backslash names are inert on
  POSIX and remain inside the root. 400-case fuzz found no escape.
- **SSRF / outbound URLs:** Hosted and local base URLs are operator-controlled environment variables only; there is
  no user-supplied URL field. Keys are read from a named env var at request time and sent only as an Authorization
  header to that configured endpoint.
- **CORS / CSRF / request smuggling:** No CORS middleware; JSON content type forces a preflight that is not granted;
  ASGI server handles framing. Default bind is `127.0.0.1`.
- **LLM-specific:** No tool execution, no automatic code execution, no auto-download, no generated file writes.
  Model output is rendered with `textContent`. Hosted source transfer requires per-request consent; local-only mode
  rejects hosted profiles. Prompt injection can influence text output only.
- **Secrets in Git:** `git grep` for common token prefixes found none; `.gitignore` excludes `.env`, `.env.*`,
  `state.json`, `data/`, `.pocketforge/`, bytecode. No credentials appear in logs or reports.

## Documented residual risks (not fixed)

1. If an operator binds `0.0.0.0` and leaves `POCKETFORGE_API_TOKEN` unset, any LAN client can read/write workspaces
   and trigger hosted inference. The default is loopback-only; token use is strongly recommended for LAN use.
2. No rate limiting: repeated failed auth or task requests are not throttled. Acceptable for a single-user local
   tool; must be revisited before any multi-user exposure.
3. In-flight HTTP generations are not killed on cancellation (best effort only).
4. Real hosted provider behaviour is unverified; no authorised free credential was used.
5. A full WCAG 2.2 AA audit and Firefox E2E were not performed; Chromium desktop/mobile checks passed.

## Security status

No known P0 or P1 vulnerability remains after remediation, with regression tests for each fix. Residual risks are
P2/operational and are documented above rather than hidden.
