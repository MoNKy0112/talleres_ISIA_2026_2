# Research: Triage Agent Evaluations

## Decision: Reuse the existing local evaluation platform

**Decision**: Use the existing MLflow 3 dependency and the Compose `eval` profile;
use the `db-eval` PostgreSQL/pgvector service for historical context.

**Rationale**: The repository already contains an MLflow GenAI deduplication
runner, scorers, an isolated evaluation DSN guard, and a Compose profile. This
avoids adding a second tracking platform or a new dependency.

**Alternatives considered**: Add another evaluation SDK or connect to the
operational database. The first duplicates the established local toolchain; the
second violates the isolation requirement and is rejected.

## Decision: Keep the golden queries separate from the seeded history

**Decision**: Store the ten queries in `evals/datasets/triage_golden.json`; call
`prepare_eval_environment()` to reset and seed the existing eight canonical
historical incidents in `db-eval`.

**Rationale**: The seeder is deliberately limited to canonical history records
and excludes reserved query incidents. It is not a loader for the triage golden
dataset. Keeping these roles separate makes query-vs-history behavior
reproducible.

**Alternatives considered**: Expand the seeder to persist all ten golden queries.
That risks evaluation cases becoming their own history and contaminating semantic
retrieval; do not do this.

## Decision: Adapt the existing rule classifier's strategy label at the eval boundary

**Decision**: Instantiate `RuleBasedTriageClassifier(strategy="heuristic")`, its
supported deterministic mode, and map its strategy to `heuristic_baseline` in
the runner's structured output. Preserve `heuristic_fallback` as a distinct
failure/degradation label.

**Rationale**: Inspection of `src/adapters/outbound/langgraph_triage_agent.py`
shows the constructor accepts `strategy`, not `strategy_name`, and only accepts
`heuristic` or `heuristic_fallback`. Passing the spec's
`strategy_name="heuristic_baseline"` is invalid. The eval-boundary mapping
preserves the intended run label and leaves `src/` unchanged.

**Alternatives considered**: Change the classifier constructor or add a new
strategy in `src/`. Rejected because the feature explicitly forbids source
changes and it would alter a shared production adapter for evaluation metadata.

## Decision: Keep deterministic and judge scoring separate and configurable

**Decision**: Use three deterministic contract scorers and one `make_judge`
rationale scorer in the evaluation layer. Configure the judge from
`GEMINI_JUDGE_MODEL` with the established `gemini:/<model>` provider URI.

**Rationale**: MLflow 3.18.1 is installed and exposes `mlflow.genai.evaluate`,
`@scorer`, and `make_judge`; current project dependencies require MLflow 3.x.
Deterministic labels remain independently testable while the judge assesses
evidence-grounding.

**Alternatives considered**: Make the LLM judge the only quality measure or add a
second judge framework. A single probabilistic score would obscure exact
classification errors; another framework is unnecessary.

## Decision: Record monthly human reviews as trace assessments

**Decision**: Review a sample of agent traces monthly and record human
`yes`/`no` feedback, rationale, and any disagreement in the MLflow trace
assessment.

**Rationale**: MLflow 3 traces already hold per-case predictions and scorer
feedback. Attaching human assessments to those traces keeps the audit linked to
the evidence without introducing another service or changing the four requested
implementation deliverables.

**Alternatives considered**: Add a separate audit database or an application
workflow. Both add infrastructure outside the requested evaluation scope.

## Decision: Keep all automated tests offline

**Decision**: Mock classifier/model construction, judge creation, DB preparation,
tracking, run creation, and evaluation calls in `tests/test_week4_triage_evals.py`.

**Rationale**: The Constitution requires a fully offline test suite. Existing
Week 4 tests already demonstrate in-memory fakes and monkeypatched judge
construction.

**Alternatives considered**: Require a running MLflow service, Docker, or Gemini
credentials for unit tests. Rejected because these make routine verification
network-dependent and non-reproducible.

## Findings and constraints

- `TriageClassifierPort` is `classify(incident_id, raw_text) -> TriageResult`.
- `LangGraphTriageAgent` returns `severity`, `recommended_team`, `rationale`,
  `strategy`, and `similar_incident_ids`; the success strategy is
  `langgraph_agent`, and fallback is `heuristic_fallback`.
- `prepare_eval_environment()` resets only its validated evaluation DSN and
  seeds eight history incidents. Embedding/index operations require Gemini at
  live runtime; tests must mock this preparation.
- `TRIAGE-09` can use the seeded canonical payment incident as historical context.
- `--skip-judge` suppresses only judge scoring. The live agent and history
  seeding still need their model/provider setup.
- Scoring is comparative, not a release threshold. The monthly human audit is a
  manual review of a sample of judge assessments; this plan does not add a
  separate audit service.
- Project dependencies already include MLflow, LangGraph, Gemini integration,
  pgvector, psycopg, and pytest. No dependency change is planned.
