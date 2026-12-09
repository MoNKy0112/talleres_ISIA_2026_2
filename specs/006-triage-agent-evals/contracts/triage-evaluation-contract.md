# Triage Evaluation Contract

This is an internal contract between the golden dataset, evaluation runner,
classifiers, scorers, and the local MLflow GenAI evaluation service. It does not
expose a new IncidentOps REST API.

## Golden dataset

Location: `evals/datasets/triage_golden.json`

The file is a JSON array of exactly ten cases. Each case carries a stable
`case_id`, prediction inputs, and expected labels. The runner loads each case
into the MLflow GenAI evaluation shape:

```json
{
  "inputs": {
    "incident_id": "INC-1001",
    "raw_text": "..."
  },
  "expectations": {
    "case_id": "TRIAGE-01",
    "severity": "P0",
    "recommended_team": "Backend-Core",
    "expected_agent_strategy": "langgraph_agent"
  }
}
```

`case_id` is retained with expectations so `predict_fn` receives only classifier
arguments. Golden expectations are labels for evaluation and are not inputs to
either classifier. Before evaluation/tracing, the runner sanitizes report text
using the existing redaction policy so the original sensitive text is not stored
in the trace or sent to Gemini. The exact ten cases and labels are in FR-002 of
`spec.md`.

## Prediction contract

The shared prediction callable receives `incident_id` and `raw_text` as keyword
arguments from `inputs`. It returns a structured mapping containing:

- `severity`
- `recommended_team`
- `rationale`
- `strategy`
- `component` when available

The deterministic baseline is called through its supported `strategy="heuristic"`
mode and normalized to `strategy="heuristic_baseline"` at the evaluation
boundary. Successful LangGraph results retain `langgraph_agent`; failures retain
`heuristic_fallback`. Historical incident IDs may be used inside local
classification context but MUST NOT be included in judge-visible inputs or
outputs.

## Scorer contract

Three deterministic `@scorer` functions return `mlflow.entities.Feedback` with
`value` `"yes"` or `"no"` and an explanatory rationale:

1. `severity_exact_match`: exact equality between output and expected severity.
2. `team_exact_match`: exact equality between output and expected team.
3. `domain_contract_and_strategy`: allowed domain severity/team literals and
   strategy equality to `expectations["expected_agent_strategy"]`.

The rationale judge is `triage_rationale_quality`, uses a `"yes"`/`"no"` feedback
value and `generate_rationale_first=True`, and takes its model from
`GEMINI_JUDGE_MODEL` (default `gemini-2.5-flash`) using `gemini:/<model>`.
`--skip-judge` omits only this judge; deterministic scorers remain active.

Before any case or history text is sent to Gemini for classification, embeddings,
or judging, the existing sensitive-text redaction requirements apply. Historical
IDs remain local references and are not judge prompt content.

## Monthly human audit

At least monthly, a reviewer selects a sample of agent traces in the local MLflow
experiment, records a human `"yes"`/`"no"` rationale assessment, and notes every
disagreement with the automated rationale judge on the corresponding trace. This
uses MLflow trace assessments; it does not add a separate database or service.

## Evaluation tracking and database isolation

- Tracking URI: `MLFLOW_TRACKING_URI`, defaulting to the local MLflow service.
- Experiment: `incidentops-triage-evals`.
- Runs: `triage_rules_baseline` and `triage_langgraph_agent`.
- Preparation: call `prepare_eval_environment()` and use only `db-eval` for
  repository/history and pgvector access.
- No run, reset, or fallback may use or alter operational `db`.
- Both runs consume the same ten-case dataset. Results are comparative; no
  metric threshold blocks a release.

## Offline test contract

Tests replace MLflow tracking/run/evaluation calls, Gemini/judge construction,
database preparation, semantic storage, and classifier execution with
deterministic doubles. The required test command must not call Gemini, Docker,
PostgreSQL, or an MLflow server.
