# Dependency Audit

Date: 2026-11-28. All checks used free tooling in isolated virtual environments; no paid service was used.

## Declared dependencies

`requirements.txt` has four direct, open-source requirements:

- `fastapi>=0.110,<1`
- `uvicorn[standard]>=0.27,<1`
- `pydantic>=2,<3`
- `httpx>=0.27,<1`

No model download library, telemetry SDK, cloud SDK or billing package is required. Optional runtime dependencies
(Ollama, llama.cpp) are external binaries, not Python packages.

## Clean installation evidence

A fresh Python 3.10.12 venv was created from scratch, installed with `pip install -r requirements.txt`, then:

- `pip check` → `No broken requirements found.`
- Resolved versions: FastAPI 0.162.5, Pydantic 2.14.4, httpx 0.29.0, uvicorn 0.54.0.
- `python -m unittest discover -s tests` → 48 tests, OK.
- Import smoke: `create_app().title == 'PocketForge'`, 7 routes.
- Working environment Python 3.14.9 with FastAPI 0.133.1 also passes 48/48.

## Vulnerability scan

`pip-audit -r requirements.txt` (in the isolated audit venv) → **No known vulnerabilities found**.

## Static analysis

- Ruff (isolated, `E4,E7,E9,F`) → clean after removing 6 unused imports. Test files use `sys.path.insert`, so
  `E402` is ignored for `tests/*.py` in CI.
- Bandit (`-q -r app`) → no findings. Two `try/except/pass` handlers are intentional best-effort cleanup and carry
  explicit `# nosec B110` markers with explanatory comments.
- `python -m compileall -q app tests` → clean (also a CI step).

## SBOM

`docs/sbom.json` is a minimal CycloneDX 1.5 component list generated from `pip list --format=json` in a fresh venv
containing only `requirements.txt`. It records 24 runtime components; `pip`/`setuptools` in that venv are
environment tooling and are excluded. Regenerate with:

```bash
python3 -m venv /tmp/pf-sbom && /tmp/pf-sbom/bin/pip install -r requirements.txt
/tmp/pf-sbom/bin/pip list --format=json
```

## Unverified / limitations

- Mypy/Pyright type checking: not run (no config, would require new dev dependencies).
- Semgrep: not installed; no heavyweight tool added to the host.
- License compatibility was not reviewed by a lawyer; all four declared packages are permissively licensed
  open-source projects.
- Transitive dependency pinning is intentionally loose in `requirements.txt`; the SBOM records the versions that
  were actually verified.
- Mutation testing (`mutmut`) and Hypothesis were unavailable in the offline toolchain; a 400-case stdlib-random
  path fuzz was used instead. Coverage percentage is not claimed as a correctness measure.
