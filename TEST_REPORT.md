# PocketForge — Test Report

2026-11-29; Python 3.14.9, Linux 6.8.0-124-generic; audit venv with FastAPI 0.165.0, Pydantic 2.14.4, httpx 0.29.0, ruff 0.17.6, bandit 1.9.4.

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -v` (pre-existing hardened tree) | 48 tests, OK |
| `python -m unittest discover -s tests -v` (final tree) | **50 tests, OK** in ~1.0 s |
| `ruff check --isolated --select E4,E7,E9,F --per-file-ignores 'tests/*.py:E402' app tests` | 0 findings |
| `bandit -q -r app` | 0 high severity |
| `pip check` | No broken requirements |
| Real uvicorn server on 127.0.0.1 (fresh temp data dir) | indices/headers/auth/CRUD/traversal/task/status/restart all as expected |
| Browser at 390×844 | no horizontal overflow; six 44px buttons; title `🐴 PocketForge` |

Adversarial coverage (pre-existing 48 tests, preserved): path fuzz (400 cases), symlink/null-byte/absolute traversal, token on every API route, oversized bodies, CSP headers, malformed provider JSON/status/choices, provider client cleanup, load status responsiveness, load cancellation, coalesced concurrent loads, failed-write integrity, corrupt state recovery, 12 concurrent job appends, context limit, wrong types → 422, Unicode filenames, data preservation across restart. Added: memory-budget race and secret non-disclosure.

Mutation testing (scratch copy): removing in-flight budget reservation killed the new budget test (1/1 mutant killed).

Fixed in this audit: PF-1 budget race, PF-2 lint violations. No unresolved functional defect in the tested scope.
