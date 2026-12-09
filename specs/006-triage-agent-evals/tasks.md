---

description: "Implementation task list for triage agent evaluations"
---

# Tasks: Triage Agent Evaluations

**Input**: Design documents from `/specs/006-triage-agent-evals/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Tests**: Acceptance scenarios in `spec.md` explicitly name offline acceptance tests; include tests as required deliverables.

**Organization**: Tasks are grouped by user story. Preserve the four requested implementation deliverables and do not modify `src/`.

## Phase 1: Setup

**Purpose**: Confirm existing evaluation package conventions and keep implementation within the planned paths.

- [x] T001 Verify `evals/datasets/`, `evals/scorers/`, and the evaluation seeder are present; keep implementation confined to the four deliverables `evals/datasets/triage_golden.json`, `evals/scorers/triage_scorers.py`, `evals/run_triage_eval.py`, and `tests/test_week4_triage_evals.py`
- [x] T002 [P] Confirm the offline validation commands in `specs/006-triage-agent-evals/quickstart.md` match the repository's `uv` and Ruff configuration

## Phase 2: Foundational

**Purpose**: Establish offline proof that evaluation database safety checks reject the operational database.

- [x] T003 Add offline tests for `evals.seed_corpus._validate_eval_dsn` that accept a dedicated `_eval` database and reject the operational database or a DSN equal to `DATABASE_URL` in `tests/test_week4_triage_evals.py`

**Checkpoint**: Evaluation database isolation has an offline regression test before runner integration begins.

## Phase 3: User Story 1 - Compare triage quality (Priority: P1) 🎯 MVP

**Goal**: Define golden cases and deterministic severity, team, and contract/strategy feedback.

**Independent Test**: Run the dataset coverage and deterministic scorer acceptance tests in `tests/test_week4_triage_evals.py` without network access; verify ten unique cases cover every required severity/team and scorer feedback accepts/rejects expected and malformed outputs.

### Tests for User Story 1

- [x] T004 [US1] Add offline acceptance tests for ten-case coverage and severity/team exact matches in `tests/test_week4_triage_evals.py`
- [x] T005 [US1] Add offline acceptance tests for invalid severity/team, unexpected strategy, baseline strategy, and `heuristic_fallback` rejection in `tests/test_week4_triage_evals.py`

### Implementation for User Story 1

- [x] T006 [US1] Populate the ten golden cases and MLflow `inputs`/`expectations` records in `evals/datasets/triage_golden.json`, preserving `GoldenTriageCase.case_id`, `GoldenTriageCase.incident_id`, `GoldenTriageCase.raw_text`, `GoldenTriageCase.severity`, `GoldenTriageCase.recommended_team`, and `GoldenTriageCase.expected_agent_strategy` from `specs/006-triage-agent-evals/data-model.md`
- [x] T007 [US1] Implement `severity_exact_match`, `team_exact_match`, and `domain_contract_and_strategy` in `evals/scorers/triage_scorers.py`; return explanatory positive/negative MLflow `Feedback` and enforce `ClassifierOutput.severity`, `ClassifierOutput.recommended_team`, and `ClassifierOutput.strategy` constraints from `specs/006-triage-agent-evals/data-model.md`

**Checkpoint**: US1 is independently verifiable through dataset and deterministic scorer tests, with no live services.

## Phase 4: User Story 3 - Run an isolated repeatable comparison (Priority: P1)

**Goal**: Run the baseline and agent against the same dataset, use only `db-eval`, and report metrics without a threshold.

**Independent Test**: With MLflow, seeder, repository/store and classifiers replaced by doubles, verify named runs, identical dataset inputs, database isolation, and `--skip-judge` behavior using `tests/test_week4_triage_evals.py`.

### Tests for User Story 3

- [x] T008 [US3] Add offline runner tests for named baseline/agent runs, same ten-case dataset, and `db-eval` isolation in `tests/test_week4_triage_evals.py`
- [x] T009 [US3] Add offline runner tests that `--skip-judge` retains deterministic scorers and metrics remain informational in `tests/test_week4_triage_evals.py`

### Implementation for User Story 3

- [x] T010 [US3] Implement dataset loading, CLI options, local MLflow experiment setup, two named evaluation runs, and informational metric reporting in `evals/run_triage_eval.py` using the prediction contract in `specs/006-triage-agent-evals/contracts/triage-evaluation-contract.md`
- [x] T011 [US3] Wire `prepare_eval_environment()` and the evaluation DSN into repository/semantic-store construction in `evals/run_triage_eval.py`; instantiate the rule classifier with supported `strategy="heuristic"` and map its output to `heuristic_baseline`, without changing `src/` or falling back to operational `db`
- [x] T012 [US3] Implement report/context sanitization and judge-visible input/output filtering in `evals/run_triage_eval.py` so sensitive text is redacted before Gemini use and historical incident IDs remain local, as required by `specs/006-triage-agent-evals/contracts/triage-evaluation-contract.md`

**Checkpoint**: Both runs can be exercised using test doubles; no database, Docker, Gemini, or MLflow service is required by tests.

## Phase 5: User Story 2 - Verify rationale grounding (Priority: P2)

**Goal**: Configure an offline-constructible rationale judge and document the monthly human comparison of sampled judgments.

**Independent Test**: Construct the judge with `make_judge` patched and assert its configured model URI and feedback settings; verify monthly audit procedure and disagreement recording are documented in the evaluation quickstart/contract.

### Tests for User Story 2

- [x] T013 [US2] Add offline acceptance tests for configured/default judge model URI, judge name, yes/no feedback type, rationale-first setting, and judge omission in `tests/test_week4_triage_evals.py`
- [x] T014 [US2] Add an offline test for the `TRIAGE-09` historical-context case using a fake semantic store and fake classifier/model in `tests/test_week4_triage_evals.py`

### Implementation for User Story 2

- [x] T015 [US2] Implement `build_triage_rationale_judge` in `evals/scorers/triage_scorers.py` with `GEMINI_JUDGE_MODEL`, default `gemini-2.5-flash`, URI `gemini:/<model>`, `Literal["yes", "no"]`, rationale-first generation, and evidence-grounding instructions
- [x] T016 [US2] Connect the optional rationale judge to the agent run in `evals/run_triage_eval.py`; keep deterministic scorers active when `--skip-judge` is selected and exclude historical IDs and unsanitized text from judge context
- [x] T017 [US2] Document the monthly sample review, human yes/no assessment, and discrepancy recording on corresponding MLflow traces in `specs/006-triage-agent-evals/quickstart.md` and `specs/006-triage-agent-evals/contracts/triage-evaluation-contract.md`

**Checkpoint**: Judge construction and history-context behavior are tested offline; monthly human review remains a documented manual operation.

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Validate all acceptance scenarios and ensure the implementation respects repository boundaries.

- [x] T018 [P] Run the full constitutional Ruff gate with `uv run ruff check src/ evals/ tests/` and resolve findings without modifying files under `src/`
- [x] T019 [P] Run the full constitutional offline pytest gate with `uv run pytest -v`; ensure no external APIs, credentials, Docker, or MLflow server are required
- [x] T020 Verify no files under `src/` were modified and the quickstart commands match the completed runner in `specs/006-triage-agent-evals/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on setup; eval-database safety regression coverage blocks runner integration.
- **US1 (Phase 3)**: Dataset and scorer work starts after setup; delivers the MVP.
- **US3 (Phase 4)**: Depends on US1 dataset/scorers because both named runs consume them.
- **US2 (Phase 5)**: Depends on US3 runner integration for the optional judge; judge construction can be implemented/tested independently within the story.
- **Polish (Phase 6)**: Depends on all selected stories.

### User Story Dependencies

- **US1 (P1)**: Starts after Phase 2; independent dataset/scorer increment and MVP.
- **US3 (P1)**: Requires the golden dataset and deterministic scorers from US1; can be developed with mocks before production-style live runs.
- **US2 (P2)**: Judge builder is independent, but end-to-end judge wiring depends on the runner from US3.

### Within Each User Story

- Acceptance-test tasks that edit the shared test file should be coordinated or serialized to avoid conflicts.
- Implementers should make the named acceptance tests pass before marking a story complete.
- Preserve `src/` as read-only throughout this feature.

## Parallel Opportunities

- **Setup**: T002 can run alongside T001.
- **US1**: T006 (dataset) can be prepared independently from T007 (scorers); T004 and T005 share one test file and should be coordinated.
- **US3**: T008 and T009 share one test file, and T010-T012 share the runner file; coordinate/serialize these edits.
- **US2**: T013 and T014 share one test file; T015 can be developed independently from runner integration T016; T017 edits only documentation.
- **Overall**: Dataset, scorer, and runner/test scaffolding can proceed after the foundational database-isolation test when changes to shared files are coordinated.

## Parallel Example: User Story 1

```text
Task: T004/T005 — add dataset and deterministic-scorer acceptance cases in tests/test_week4_triage_evals.py (coordinate one test-file owner)
Task: T006 — populate evals/datasets/triage_golden.json
Task: T007 — implement deterministic scorers in evals/scorers/triage_scorers.py
```

## Implementation Strategy

### MVP First (User Story 1)

1. Complete setup and dataset foundation.
2. Complete US1 dataset and deterministic scorers.
3. Validate `tests/test_week4_triage_evals.py` offline for coverage and scorer outcomes.
4. Stop for MVP review; no live model/database services are needed.

### Incremental Delivery

1. Add US3 runner orchestration, database isolation and named comparisons.
2. Add US2 rationale judge and monthly manual audit procedure.
3. Run the full offline suite and Ruff checks; only run the live comparison separately with explicitly configured local services and Gemini access.

### Suggested Parallel Work

After T003, a dataset owner can complete T006 while another contributor prepares scorer tests and implementation (T004/T005/T007); keep edits to `tests/test_week4_triage_evals.py` coordinated. Once deterministic scorers are stable, runner scaffolding and judge construction can proceed in parallel, but changes within `evals/run_triage_eval.py` should be serialized.
