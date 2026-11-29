# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-11-28

### Added

- Mobile-first FastAPI UI with workspace/file editor, runtime status, task
  selection, model override, hosted-source consent toggle and API token field.
- Workspace CRUD with path containment and optional bearer-token API protection.
- Six small-model profiles (0.5B/1B/3B, Q4/Q5) and task-specific routing.
- On-demand model lifecycle with hard memory budget, LRU eviction, explicit
  unload/cancel and bounded job metrics.
- Local OpenAI-compatible adapter, experimental hosted adapter, privacy gate
  for source escalation.
- Offline unit and adversarial suite (50 tests), HTTP E2E checks, GitHub Actions CI,
  `.env.example`, security and contribution documentation.

### Fixed

- OpenAI-compatible requests now include the required `model` field; without
  it a real local endpoint rejected every generation request.
- Local-only mode rejects hosted model profiles with HTTP 400 instead of a
  confusing 502.
- Negative `max_tokens` values are clamped to 1 instead of being sent to the
  provider.
- Concurrent model loads now reserve in-flight memory so two loads cannot
  exceed the configured budget.

### Verified

- Real local inference with an existing Ollama `qwen3.5:0.8b` model.
- 17/17 HTTP end-to-end checks against a synthetic local compatible server.
- Desktop and 390×844 browser interaction with no layout overflow.

### Not verified

- Standalone llama.cpp `llama-server` binary (not installed on the test machine).
- Any real hosted provider (no authorised free credential was used).
