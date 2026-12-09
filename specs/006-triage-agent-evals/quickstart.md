# Quickstart: Triage Agent Evaluations

## Prerequisites

- Python environment and dependencies synchronized with `uv`.
- For a live comparison only: Docker Compose, `GEMINI_API_KEY`, and an accessible
  local MLflow tracking service. `GEMINI_JUDGE_MODEL` is optional and defaults
  to `gemini-2.5-flash`.
- `EVAL_DATABASE_URL` must target the isolated PostgreSQL database
  `incidentops_eval` exposed by `db-eval`; do not point it at operational `db`.

## Offline validation

From the repository root:

```powershell
uv sync
uv run ruff check src/ evals/ tests/
uv run pytest -v
```

Expected result: all evaluation dataset, scorer, judge-construction, and runner
orchestration checks pass without network access, Docker, Gemini credentials, or
an MLflow server.

## Live local evaluation

Start only the isolated evaluation services:

```powershell
docker compose --profile eval up -d db-eval mlflow
```

Set the runtime values in the local `.env` file, including
`EVAL_DATABASE_URL`, `GEMINI_API_KEY`, and (if non-default) `MLFLOW_TRACKING_URI`.
Then run:

```powershell
uv run --env-file .env python -m evals.run_triage_eval
```

For a run without rationale judging:

```powershell
uv run --env-file .env python -m evals.run_triage_eval --skip-judge
```

`--skip-judge` skips only the rationale judge. The LangGraph classifier and
seeding embeddings still require their model access. The runner reuses
`prepare_eval_environment()` and must not connect to or modify operational `db`.

## Review results

Compare aggregate and per-case results for `triage_rules_baseline` and
`triage_langgraph_agent` in the `incidentops-triage-evals` MLflow experiment.
Metrics are informational and do not impose an acceptance threshold.

At least once each month, a reviewer selects a sample of agent traces in the
local MLflow experiment, compares judge rationales with human judgments, and
records human feedback and any disagreements on the corresponding traces.

See [the evaluation contract](contracts/triage-evaluation-contract.md) for the
dataset, prediction, scorer, run, and isolation interfaces, and
[the data model](data-model.md) for case/result entities.
