# Contributing

Thanks for helping improve PocketForge. Keep changes small and verifiable.

## Setup

```bash
git clone https://github.com/kitkit60/pocketforge.git
cd pocketforge
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
./scripts/run.sh
```

Python 3.10+ is required. The test suite is offline and uses a temporary data
directory; it does not need a model, provider account or network access.

## Rules

- Do not commit real API keys, tokens, `.env` files, state files, databases or
  local workspace data. `POCKETFORGE_*_KEY_ENV` must name an environment
  variable, never contain the key.
- Prefer local-first behaviour. Hosted escalation must remain explicit and
  consent-gated.
- Add a regression test for every bug fix. Do not weaken a privacy gate to make
  a test pass.
- Run the full unit suite before opening a pull request. If you change the UI,
  check both a desktop viewport and 390×844.
- Do not add paid dependencies, telemetry or automatic model downloads.

## Pull requests

Describe the behaviour changed, the exact test command and its result, and any
integration you could not verify. Link issues when relevant. Keep the README
and `.env.example` in sync with configuration changes.

## Reporting bugs

Use the bug report template and include the exact command, exit code and
sanitised output. Never paste tokens or private source into an issue.
