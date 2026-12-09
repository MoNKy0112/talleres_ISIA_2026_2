# Implementation Plan: Triage Agent Evaluations

**Branch**: `006-triage-agent-evals` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-triage-agent-evals/spec.md`

## Summary

Deliver a ten-case triage golden dataset, deterministic MLflow scorers plus a
configurable rationale judge, and a runner that compares the rule classifier
with the LangGraph agent in two named runs. The runner reuses
`prepare_eval_environment()` and `db-eval`; all unit tests mock model, Docker,
database, and MLflow boundaries. No files under `src/` are changed.

Instantiate the baseline with the actual supported constructor
`RuleBasedTriageClassifier(strategy="heuristic")`; normalize its returned
strategy to `"heuristic_baseline"` only in the evaluation output adapter. The
classifier accepts `"heuristic"` and `"heuristic_fallback"`; this plan preserves
that interface and does not modify `src/`.

## Technical Context

**Language/Version**: Python 3.10+; repository runtime is Python 3.12 managed by `uv`.

**Primary Dependencies**: Existing MLflow 3.x (`mlflow.genai.evaluate`, `@scorer`,
`make_judge`), LangGraph, `langchain-google-genai`, pgvector, psycopg, pytest.
No new dependency is required.

**Storage**: PostgreSQL/pgvector in isolated `db-eval` for seeded historical
incidents; MLflow tracking service in the `eval` Compose profile. The operational
`db` database is never used by this workflow.

**Testing**: `pytest` fully offline using in-memory corpus doubles and monkeypatched
Gemini, MLflow, PostgreSQL, Docker, and runner-construction boundaries. Ruff checks
the new `evals/` and test code.

**Target Platform**: Local development environment with Docker Compose; the live
evaluation runner connects to the local MLflow and evaluation database services.

**Project Type**: Internal Python evaluation CLI and supporting test/data package.

**Performance Goals**: Process 10 golden cases in each of two runs. No latency or
throughput SLO is required for this fixed, sequential evaluation.

**Constraints**: Do not modify `src/`; use only `db-eval`; require external model
access only for live classification, embeddings, and judge execution. The unit
suite remains offline. Metrics are comparative and informational, not release
thresholds. Judge inputs and classifier context must follow existing Gemini
redaction rules. Human rationale review occurs monthly.

**Scale/Scope**: One dataset of 10 cases, two classifier runs, four scorers (three
deterministic and one judge), and one monthly human review sample.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Research Gate

- **Hexagonal isolation — PASS**: New evaluation logic is confined to `evals/`;
  `src/domain/`, `src/application/`, and inbound adapters do not import MLflow.
- **No source edits — PASS**: The four implementation deliverables are under
  `evals/` and `tests/`; no file in `src/` is planned for modification.
- **Operational data isolation — PASS**: Reuse the DSN-guarded
  `prepare_eval_environment()` and its dedicated `db-eval` target. Never derive
  the evaluation connection from the operational database.
- **Offline quality — PASS**: Tests replace external service boundaries with
  in-memory fakes and monkeypatches; they do not start Docker or call Gemini or
  MLflow.
- **Sensitive data — PASS**: Any text sent to Gemini, including judge context,
  follows the existing redaction policy; historical incident IDs are excluded
  from judge-visible inputs and outputs.
- **Evaluation semantics — PASS**: Score the rules baseline distinctly from an
  agent-success result; report metrics without introducing a pass threshold.
- **Audit obligation — PASS WITH MANUAL OPERATION**: Provide a monthly review
  procedure for sampled judge assessments; automated evaluation does not claim to
  replace human review.

No constitution violations or complexity exceptions are required.

## Project Structure

### Documentation (this feature)

```text
specs/006-triage-agent-evals/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── triage-evaluation-contract.md
```

### Source Code (repository root)

```text
evals/
├── datasets/
│   ├── dedup_golden.json
│   └── triage_golden.json             # New: 10 labeled triage cases
├── scorers/
│   ├── dedup_scorers.py
│   └── triage_scorers.py              # New: exact, contract, and judge scorers
├── run_dedup_eval.py
├── run_triage_eval.py                 # New: named baseline and agent runs
└── seed_corpus.py                     # Reused unchanged

tests/
├── test_week4_dedup_evals.py
└── test_week4_triage_evals.py         # New: offline coverage

src/                                    # Unchanged
```

**Structure Decision**: Add the triage dataset, scorers, and runner alongside
existing dedup evaluation tooling. Reuse the current seeder as a dependency, not
as the golden dataset loader; the historical seed corpus and the ten triage
queries have separate roles.

## Phase 0: Outline & Research

See [research.md](research.md). Repository inspection resolved the local API,
storage, and test-boundary questions. The constructor mismatch is handled by an
evaluation-layer strategy adapter; no clarification is needed before design.

## Phase 1: Design & Contracts

- [data-model.md](data-model.md) defines golden cases, classifier outputs,
  scorer feedback, runs, and human audit records.
- [contracts/triage-evaluation-contract.md](contracts/triage-evaluation-contract.md)
  defines the JSON dataset envelope, prediction/scorer contract, run identities,
  and isolation requirements.
- [quickstart.md](quickstart.md) gives offline validation and live local-run
  commands, including the fact that `--skip-judge` does not remove Gemini
  requirements for the classifier or seeding embeddings.

### Post-Design Constitution Gate

- **Hexagonal isolation — PASS**: Evaluation imports and MLflow use stay in
  `evals/`; no new core import boundary is introduced.
- **No source edits — PASS**: All planned implementation paths are outside `src/`.
- **Evaluation DB — PASS**: Preparation is delegated to the existing isolated
  seeder; its guarded evaluation DSN is used for semantic history.
- **Offline tests — PASS**: Orchestration, scorers, judge construction, and data
  loading are tested without external services.
- **Privacy and monthly audit — PASS**: Model-bound text is sanitized; the judge
  cannot see historical IDs; the quickstart describes the monthly human review
  as a manual operational step.
- **No scoring gate — PASS**: Metrics are reported for comparison only.

## Complexity Tracking

No constitution violations requiring complexity tracking.
