# PocketForge — Security Audit

2026-11-29.

## Automated checks

- Ruff (`E4,E7,E9,F`, with `tests/*.py:E402`): 0 findings.
- Bandit (`-q -r app`): no high-severity findings; best-effort cleanup paths are explicitly `# nosec B110` with comments.
- `pip check`: no broken requirements. No secret scan findings in tracked files (CI secret-scan step present).
- Secret scan of working tree and history: no API keys, tokens or private keys; `.env.example` contains placeholders only, and its token line uses a placeholder name.
- Workflow: `permissions: contents: read`; no untrusted interpolation into `run:`; first-party tag-pinned actions.

## Threat model and controls

| Threat | Control | Evidence |
|---|---|---|
| Cross-workspace/path traversal | `safe_join` resolution + containment, symlink escape rejection, 400-case fuzz | unit tests + live 400 responses for `../../`, absolute and `../` paths |
| XSS in workspace file names / API errors | CSP with `script-src 'self'`, DOM `textContent` only, JSON error bodies | browser layout test + source assertions |
| Unauthenticated API access | optional bearer token on all `/api` routes, constant-time compare | 401 without token live; 200 with token |
| Secret leakage | `Settings.public_dict()` omits key name/value/token; hosted key read from env by name | new regression test + live health probe |
| Resource exhaustion | 2 MiB body cap, field length limits, context estimate, memory budget reservation | 413/400/422 tests + budget-race test |
| Malformed provider responses | JSON/type/choice validation → HTTP 502, no traceback | 7 provider-failure tests |
| CSRF/clickjacking | CSP `frame-ancestors 'none'`, `X-Frame-Options: DENY`, bearer header (not cookie) | header assertions in browser + tests |
| Accidental in-place/corrupt writes | atomic temp-file + rename for workspace writes and state | failure-injection tests |

## Residual risks (not silently waived)

- **Medium (architectural, documented):** no per-user accounts or tenant isolation. Anyone holding the single API token can read/write every workspace. Do not expose this app to multiple mutually distrusting users; keep the default 127.0.0.1 bind.
- **Medium:** generation cancellation is not implemented for an in-flight provider request; `/models/cancel` cancels loads/queued models only.
- **Low:** hosted/local runtime base URLs are operator-configured and are not validated against internal networks; only configure endpoints you trust.
- **Low:** rate limiting is not implemented; the token plus loopback bind are the current mitigation.
- No unresolved critical or high-severity implementation defect remains for the intended single-user local deployment.
