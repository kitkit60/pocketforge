# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |

## Reporting a vulnerability

Use GitHub's **private vulnerability reporting** for `kitkit60/pocketforge`.
Do not open a public issue for a security problem, and do not include real
tokens, credentials, source code or private data in a report.

Include the affected version, reproduction steps and the impact. You should
receive an acknowledgement once the report is triaged.

## Security model

- PocketForge binds to `127.0.0.1` by default. Exposing it to a network is the
  operator's responsibility; set `POCKETFORGE_API_TOKEN` before doing so.
- Secrets are read from environment variables only. Keys and key-variable names
  are never returned by `/api/health` or any other endpoint.
- Workspace paths are contained under `POCKETFORGE_DATA_DIR`; traversal and
  absolute paths are rejected.
- Sending workspace source to a hosted provider requires explicit
  `allow_escalation: true` on each request. Local-only mode cannot escalate.
- No telemetry, analytics, source uploading or automatic model downloads exist.
- State files contain job metrics only, never prompts or source text.

## Scope notes

Hosted-provider integration is experimental and was verified only against a
local synthetic OpenAI-compatible server. Do not assume real-provider
compatibility without your own testing.
