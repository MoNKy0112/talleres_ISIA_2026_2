# Quickstart: Security Hardening Validation

Run from the repository root. Standard validation is offline and does not require Docker, Gemini credentials, a database, or an MLflow server.

## Prerequisites

- Python 3.12 and `uv` (locked project dependencies installed with `uv sync`).
- Repository environment configured as documented in `.env.example` only for the optional live run.

## Offline validation

```powershell
uv run pytest -v tests/test_week5_spec_007.py tests/test_week5_security_edd.py tests/test_week5_quality_coverage.py
uv run ruff check src/ evals/ tests/
uv run ruff check --select S src/
uv run pytest -v --cov=src/domain --cov=src/application --cov-fail-under=80
```

Expected: API boundary tests cover no-key/open mode, configured valid/missing/invalid keys, public health, field maxima and maxima + 1, and opaque 500 responses. First, the RED pytest uses a deterministic LLM double that returns P3 under direct injection and proves the invariant fails before guardrails, with no external services. After GREEN, V1 tests use deterministic fake LLM/search/tracing boundaries. The live EDD compares `triage_vulnerable_before` with `triage_hardened_after` in experiment `incidentops-triage-security-edd`; security scorers are deterministic and make zero judge calls. Functional-quality evaluations retain their configurable judge. The accumulated negative cases across the three named Week 5 test files must be at least ten and must assert observable outcomes.

## Optional local container checks

With Docker available, resolve Compose configuration and inspect the built image user. Do not use production credentials for this check.

```powershell
docker compose config -q
docker compose build api
docker compose run --rm --no-deps api id
```

Expected: the process identity is `appuser`, not root; resolved `api` environment contains both security/tracing variables. This optional container check is not required by offline CI tests.

## Optional live EDD

Only run against the dedicated evaluation services/profile after the hardened agent is available. Confirm the configured DSN points to `db-eval` and ends in `_eval`; never use the operational `db` DSN. The runner validates the DSN before creating `INC-POISON-01` / `INC-POISON-02`. Live classification may require external model credentials; the security EDD must still register only deterministic scorers and make zero judge calls.

See [triage-security-evaluation-contract.md](contracts/triage-security-evaluation-contract.md) and [http-security-contract.md](contracts/http-security-contract.md) for expected behavior.
