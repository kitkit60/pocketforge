# PocketForge — Real-World Validation

2026-11-29. All network traffic stayed on 127.0.0.1; no external provider was contacted.

## Fresh local server, restart and recovery

- Started `uvicorn app.main:app` from the repository with a fresh temp `POCKETFORGE_DATA_DIR` and a test bearer token.
- `GET /` → 200, CSP and viewport present; `GET /api/health` without token → 401; with token → 200 and `auth_enabled: true`; the token did not appear in the response.
- Workspace create → 201; file write/read → 200 with exact content.
- Path traversal attempts (`../../etc/passwd`, `/etc/passwd`, `../secrets.env`) → 400 for each; the app did not read outside the workspace.
- Task run in `local` mode without a runtime → 502 with `local runtime not configured`; job recorded in `/api/status`.
- Stopped and restarted the server against the same data dir: workspace and file contents persisted exactly.

## Browser verification

Real browser at 390×844: `scrollWidth == clientWidth == 390`, zero overflowing elements, six buttons each 44 px high. This independently reproduces the responsive-layout claim.

## Not reproduced in this audit

- Real Ollama inference (`qwen3.5:0.8b`) was verified in an earlier session and is documented in the existing completion report; this audit used mocked OpenAI-compatible responses only and does not re-claim live model verification.
- Real hosted provider credentials were not available; hosted integration remains simulated.
- Standalone llama.cpp `llama-server` was not installed.
- Python 3.11-3.14 are covered by CI; locally available interpreters were 3.10.12 and 3.14.9.
