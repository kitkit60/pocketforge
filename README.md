# PocketForge

Mobile-first, cloud-powered development environment for modest hardware.
A small FastAPI server serves a touch-friendly workspace/editor UI and exposes a
task API with **local-first**, **hosted** and **hybrid** inference. No model is
downloaded, loaded or billed automatically.

## Requirements

- Python 3.10+ and pip. Verified on Python 3.14 with FastAPI 0.165.
- Free/open-source dependencies only: `fastapi`, `uvicorn[standard]`, `pydantic`, `httpx`.
- Optional: a local OpenAI-compatible endpoint (existing Ollama installation or a
  user-started `llama-server`) for inference. The UI and workspace features work
  without one; only task execution needs a runtime.
- No model download, no cloud account and no payment method are required.

## Quick start (first run)

```bash
git clone https://github.com/kitkit60/pocketforge.git
cd pocketforge
python3 -m pip install -r requirements.txt
cp .env.example .env            # optional; all variables have safe defaults
./scripts/run.sh
# open http://127.0.0.1:8765
```

1. Open the page on your phone or laptop.
2. Create a workspace with **New**, then save a file with **Save file**.
3. Choose a task and mode. With no runtime configured, use `local only` only
   after starting a compatible endpoint, or leave the task run unused.
4. Check **Runtime status** for `local: ready` / `hosted: not configured`.
5. Use **Unload models** to release the loaded model handle.

A phone-width demonstration is at [`docs/screenshot-mobile.png`](docs/screenshot-mobile.png)
(generated from a local synthetic workspace; no real project data is shown).

## What actually works

- Workspace management: create a workspace, edit/save/read/delete files under a
  confined data directory; path traversal is rejected.
- Model catalog: six configurable profiles (0.5B / 1B / 3B, Q4 and Q5) with
  context sizes, capability sets and estimated memory. This is a catalog only —
  GGUF files are never downloaded by the app.
- Task routing: `completion`, `classification`, `explanation`, `debugging` and
  `reasoning` map to the smallest suitable profile; user can override the model.
- On-demand lifecycle: a model handle is created only when a task requests it,
  evicted LRU when the memory budget or `max_loaded` would be exceeded, and can
  be unloaded explicitly. Oversized models are refused before loading.
- Local inference: talks to a user-started `llama-server` (llama.cpp) through its
  OpenAI-compatible HTTP API. Install llama.cpp and supply your own GGUF; the app
  neither bundles nor fetches it.
- Hosted inference: any OpenAI-compatible endpoint configured with
  `POCKETFORGE_HOSTED_BASE_URL` and `POCKETFORGE_HOSTED_KEY_ENV` (name of an
  environment variable holding the key). Keys stay server-side and are never
  returned by any API. Use only providers authorized under your own $0 policy.
- Privacy gate: sending workspace source to a hosted provider requires explicit
  `allow_escalation: true` per request. Local-only mode refuses hosted models.
- Observability: health, profile list, resource state, load time, latency and the
  last 50 job records (no prompts or source text stored).
- Optional bearer-token protection on every `/api` route.

## Install and run

```bash
cd /home/tamim/Projects/pocketforge
python3 -m pip install -r requirements.txt       # free, open-source packages
chmod +x scripts/run.sh
./scripts/run.sh
# open http://127.0.0.1:8765 on the phone/tablet (same network: bind 0.0.0.0 explicitly)
```

Configuration (all optional except where noted):

| Variable | Meaning |
|---|---|
| `POCKETFORGE_DATA_DIR` | Where workspaces/state live (default `~/.pocketforge`) |
| `POCKETFORGE_MEMORY_BUDGET_MB` | Hard local-model memory budget (default 2048) |
| `POCKETFORGE_LLAMA_URL` | Base URL of a running `llama-server` or Ollama OpenAI-compatible endpoint, e.g. `http://127.0.0.1:8080/v1` |
| `POCKETFORGE_LLAMA_MODEL` | Model name sent to that endpoint (required by Ollama; defaults to the selected profile's GGUF hint) |
| `POCKETFORGE_HOSTED_BASE_URL` | OpenAI-compatible hosted base URL |
| `POCKETFORGE_HOSTED_KEY_ENV` | Name of the env var holding the key |
| `POCKETFORGE_HOSTED_MODEL` | Model name to send to the hosted provider; set this for real providers |
| `POCKETFORGE_API_TOKEN` | If set, all `/api` calls need `Authorization: Bearer <token>` |
| `POCKETFORGE_MAX_TOKENS` | Per-request generation cap (default 512) |

### Local GGUF example (user-supplied model)

```bash
# install llama.cpp yourself, then (example only; no download performed here):
llama-server -m /path/to/your-model-Q4_K_M.gguf --ctx-size 4096 --port 8080
export POCKETFORGE_LLAMA_URL=http://127.0.0.1:8080/v1
./scripts/run.sh
```

### Free local inference with an existing Ollama model (verified)

No model is downloaded by PocketForge. If Ollama is already running with a local model, point the app at its OpenAI-compatible endpoint:

```bash
export POCKETFORGE_LLAMA_URL=http://127.0.0.1:11434/v1
export POCKETFORGE_LLAMA_MODEL=qwen3.5:0.8b
export POCKETFORGE_MAX_TOKENS=512
./scripts/run.sh
```

Reasoning models can spend their first tokens "thinking", so a small `max_tokens` (e.g. 16) may return empty text. 512 is a practical default for them. This path was verified end-to-end with a real locally installed `qwen3.5:0.8b` model; no API key, paid provider or network model download was used.

### API example

```bash
curl -s http://127.0.0.1:8765/api/health
curl -s -X POST http://127.0.0.1:8765/api/workspaces -H 'Content-Type: application/json' \
  -d '{"name":"demo"}'
curl -s -X POST http://127.0.0.1:8765/api/tasks/run -H 'Content-Type: application/json' \
  -d '{"task":"classification","prompt":"classify: hello","mode":"local"}'
```

## Tests

```bash
cd /home/tamim/Projects/pocketforge
python3 -m unittest discover -s tests -v     # 50 tests, offline, temp data dir
```

The suite includes `tests/test_pocketforge.py` (behaviour) and
`tests/test_adversarial.py` (security, provider failures, concurrency, integrity,
path fuzzing). See [`docs/TESTING.md`](docs/TESTING.md) for the full test guide.

## Compatibility and verification status

| Area | Status | Evidence |
|---|---|---|
| Python 3.10 / 3.11 / 3.12 / 3.13 / 3.14 | Clean venv on 3.10; CI matrix covers 3.11–3.14 | 50 tests OK locally and in a fresh 3.10 venv; remote CI result depends on the pushed commit |
| Chrome-family browser, desktop | Verified locally | UI served and driven in a real browser |
| Chrome-family browser, 390×844 viewport | Verified locally | 0 overflowing elements, 44px buttons, save/reload persistence |
| Workspace CRUD and path containment | Verified | Unit + HTTP E2E + symlink/null-byte/traversal fuzz |
| Local inference via Ollama OpenAI-compatible endpoint | Verified, real model | `qwen3.5:0.8b`, text `OK` at 1024 tokens (24.1 s) |
| Standalone `llama-server` / GGUF | Not verified here | No binary installed on this machine |
| Hosted provider with real credentials | Experimental / unverified | Synthetic local server only; no paid or unauthorised provider used |
| Telemetry | None | No telemetry, analytics or source uploading code |

## Security and resource limits

- HTML responses carry a strict Content-Security-Policy plus `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`. All dynamic UI
  text is inserted with DOM text APIs, never `innerHTML`.
- Request bodies are capped at 2 MiB; file contents at 1,000,000 characters and
  prompts at 100,000 characters. Oversized requests return 413/422.
- Estimated prompt tokens plus `max_tokens` must fit the selected profile's context
  window; otherwise the API returns 400 with a specific suggestion.
- Provider failures (including 429 with `Retry-After`) become HTTP 502 with a useful
  message. There is no automatic retry, so a failed request cannot duplicate work.
- No rate limiter exists. Keep the default loopback bind, or set
  `POCKETFORGE_API_TOKEN` before exposing the server on a LAN.
- Full findings and residual risks: [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md) and [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md).
- No per-user accounts: one API token grants access to every workspace. Keep the loopback bind; do not expose to mutually distrusting users.

## Troubleshooting

- **`estimated context (...) exceeds ... tokens`** — shorten the prompt, lower
  `max_tokens`, or select a larger profile.
- **`model '' not found`** — your endpoint requires an explicit model name;
  set `POCKETFORGE_LLAMA_MODEL` or `POCKETFORGE_HOSTED_MODEL`.
- **Empty output from a reasoning model** — increase `POCKETFORGE_MAX_TOKENS`
  to 512 or more; early tokens may be consumed by internal reasoning.
- **`hosted inference with source context requires allow_escalation=true`** —
  expected privacy gate; tick the consent box only if you own the source.
- **`invalid API token`** — the server has `POCKETFORGE_API_TOKEN` set; enter
  it in the UI's API token field or send a bearer header.
- **Port already in use** — set `PORT=8766` (or another free port) before
  `./scripts/run.sh`.

## Project documentation

- [Engineering audit](ENGINEERING_AUDIT.md), [Security audit](SECURITY_AUDIT.md), [Test report](TEST_REPORT.md), [Real-world validation](REAL_WORLD_VALIDATION.md)
- [Release checklist](RELEASE_CHECKLIST.md), [Changelog](CHANGELOG.md)

## Honest limits

- No llama.cpp binary or GGUF is bundled; without `POCKETFORGE_LLAMA_URL` the
  local runtime reports "not configured". Real local inference was verified
  through an already-running Ollama OpenAI-compatible endpoint, not a bundled
  llama.cpp binary. A standalone `llama-server` install remains unverified here.
- Hosted inference was verified against a local synthetic OpenAI-compatible
  stub only. A real hosted provider was NOT used: no authorised free credential
  was available, and no paid service was touched.
- Cancellation is best-effort: a queued/unloaded model is cancelled immediately;
  an HTTP generation already in flight finishes (the server does not kill sockets).
- Memory figures are estimates from parameter count and quantization, not live RSS.
- This is a development environment, not a chat product: no multi-user accounts,
  no sandbox for executing generated code, no automatic model updates.
