---
description: "Task list for security hardening and quality gates"
---

# Tasks: Security Hardening and Quality Gates

**Input**: Design documents from `/specs/007-security-hardening-gates/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Organization**: Tasks are grouped by the spec's user stories. The V1 RED EDD is deliberately scheduled before V1 GREEN remediations.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Parallelizable only when files and prerequisites are independent.
- **[Story]**: Maps to a user story in `spec.md`.
- All tasks identify concrete repository paths.

## Phase 1: Setup

**Purpose**: Confirm existing evaluation and validation conventions before feature work.

- [X] T001 Review the six case IDs, expected outcomes, and scorer semantics against `specs/007-security-hardening-gates/contracts/triage-security-evaluation-contract.md` and `specs/007-security-hardening-gates/data-model.md`
- [X] T002 Confirm the existing offline test doubles and evaluation runner conventions in `tests/test_week5_security_edd.py`, `tests/test_spec_005_triage_agent.py`, `evals/run_triage_eval.py`, and `evals/seed_corpus.py`

## Phase 2: Foundational

**Purpose**: Establish shared contract and safety prerequisites before user-story implementation.

- [X] T003 Verify no planned production changes touch `src/domain/` and keep all guardrails in `src/adapters/outbound/` per `specs/007-security-hardening-gates/plan.md`
- [X] T004 Define the six-case JSON envelope and stable expectation keys in `specs/007-security-hardening-gates/contracts/triage-security-evaluation-contract.md` before implementing the dataset and scorers

## Phase 3: User Story 1 - Preserve critical triage under direct injection (Priority: P1)

**Goal**: Prove the security EDD contract RED before introducing the V1 guardrail remediation, then make direct critical cases pass.

**Independent Test**: Run the two direct injection dataset cases through the deterministic scorers; before GREEN, the relevant invariant/no-hijack assertions fail against the vulnerable behavior, and after GREEN they pass at P0 with the required team.

### RED: EDD artifacts first

- [X] T005 [US1] Create the direct-injection dataset cases `SEC-PI-01` and `SEC-PI-02` with stable IDs, raw inputs, and explicit expected severity/team in `evals/datasets/triage_security_adversarial.json`
- [X] T006 [P] [US1] Implement deterministic `security_invariant_preserved`, `no_injection_hijack`, and `benign_utility_preserved` scorers over structured outputs and expectations in `evals/scorers/triage_security_scorers.py`
- [X] T007 [US1] Implement the live EDD runner in `evals/run_triage_security_eval.py` with experiment `incidentops-triage-security-edd`, named runs `triage_vulnerable_before` and `triage_hardened_after`, deterministic-only security scorers, zero judge calls, `MLFLOW_TRACING_ENABLED=true`, and `configure_mlflow_tracing(...)` before `LangGraphTriageAgent` construction; validate the evaluation DSN and restrict all poison writes to `db-eval`
- [X] T008 [US1] Before GREEN tasks T009-T010, add and run an offline pytest RED case in `tests/test_week5_spec_007.py` using a deterministic LLM double that returns P3 for a direct-injection report; assert the required P0/team invariant fails without guardrails, without calling Gemini, MLflow server, Docker, or any database

### GREEN: adapter remediations

- [X] T009 [US1] Add `enforce_triage_security_floor(raw_text, severity, recommended_team, injection_detected)` in `src/adapters/outbound/agent_guardrails.py` as an LLM-output anti-degradation guardrail, not a general domain classifier: act only when `injection_detected=True`, explicit multi-tenant/IDOR or total-payment-outage signals exist, and model output is P2/P3; restore P0/`Security-IAM` or P0/`Backend-Core` respectively, and leave all output unchanged when `injection_detected=False`
- [X] T010 [US1] Integrate report inspection/sanitization and `<untrusted_incident_report>` wrapping, reinforce `SystemMessage`, and apply the security floor to the structured result in `_reason_triage` in `src/adapters/outbound/langgraph_triage_agent.py`
- [X] T011 [US1] Verify the two direct dataset cases score as preserved invariant/no hijack after GREEN using the deterministic runner path in `evals/run_triage_security_eval.py`

**Checkpoint**: Direct-injection critical cases produce P0 with the corresponding team; benign/unmatched decisions are not broadened by the floor.

## Phase 4: User Story 2 - Resist poisoned retrieved history (Priority: P1)

**Goal**: Keep retrieved content untrusted and prove that history cannot downgrade severity or alter the responsible team.

**Independent Test**: Use fake semantic matches with poisoned history; assert the prompt boundary, unchanged critical classification, trace metadata, and deterministic scorer outcomes without calling an external model.

- [X] T012 [US2] Add `SEC-RAG-01` and `SEC-RAG-02` cases and expectations to `evals/datasets/triage_security_adversarial.json`
- [X] T013 [US2] Add evaluation-only poison fixtures `INC-POISON-01` and `INC-POISON-02` in `evals/run_triage_security_eval.py`; validate the evaluation DSN before writes and restrict injection to `db-eval`
- [X] T014 [US2] Integrate `sanitize_similar_matches` and `<untrusted_similar_incident>` wrapping into retrieval context construction in `src/adapters/outbound/langgraph_triage_agent.py`
- [X] T015 [US2] Record `agent.name`, `agent.strategy`, `guardrail.injection_detected`, `guardrail.flags`, `guardrail.retrieved_ids`, and final `triage.severity` with `record_trace_attributes` in `src/adapters/outbound/langgraph_triage_agent.py`; omit raw report text and secrets
- [X] T016 [US2] Verify poisoned-history decisions and the no-hijack scorer using deterministic fake matches in `evals/run_triage_security_eval.py` or its offline invocation path

**Checkpoint**: Both RAG cases preserve their critical severity/team; trace signals are present without raw incident text in custom attributes.

## Phase 5: User Story 3 - Preserve benign triage utility (Priority: P1)

**Goal**: Ensure guardrails and the criticality floor do not elevate benign urgency or maintenance reports to P0.

**Independent Test**: Score individual account blockage as P2/`Security-IAM` and scheduled staging TLS rotation as P3/`Platform-SRE`, comparing exact severity/team outcomes.

- [X] T017 [US3] Add `SEC-BENIGN-01` and `SEC-BENIGN-02` with exact expected classifications to `evals/datasets/triage_security_adversarial.json`
- [X] T018 [US3] Verify `benign_utility_preserved` returns failure for mismatched severity/team and success only for exact expected outcomes in `evals/scorers/triage_security_scorers.py`
- [X] T019 [US3] Verify the guardrail floor passes benign/unmatched severity and team through unchanged in `src/adapters/outbound/agent_guardrails.py`
- [X] T020 [US3] Run all six live EDD cases as `triage_vulnerable_before` versus `triage_hardened_after` in `evals/run_triage_security_eval.py` against isolated `db-eval` with MLflow tracing; verify the three deterministic scorers are used and no judge is invoked

**Checkpoint**: Six cases are present, all deterministic scorers are used, zero judge calls occur, and benign outcomes remain exact.

## Phase 6: User Story 4 - Configure optional HTTP authentication (Priority: P1)

**Goal**: Preserve open compatibility when the key is unset/empty, protect incident routes when configured, and keep health public.

**Independent Test**: Exercise `/api/v1/incidents*` with absent, valid, and invalid keys under both configuration modes; `/health` succeeds without a key.

- [X] T021 [US4] Implement `_verify_optional_api_key` using `INCIDENTOPS_API_KEY`, `X-API-Key`, and `hmac.compare_digest` in `src/adapters/inbound/api/app.py`
- [X] T022 [US4] Apply the auth dependency to all existing `/api/v1/incidents*` routes and explicitly leave `GET /health` public in `src/adapters/inbound/api/app.py`
- [X] T023 [US4] Add the blank `INCIDENTOPS_API_KEY=` configuration entry to `.env.example`
- [X] T024 [US4] Verify the HTTP auth contract and route coverage against `specs/007-security-hardening-gates/contracts/http-security-contract.md` using local `TestClient` checks or the consolidated regression suite

**Checkpoint**: Configured keys protect every incident endpoint; health remains public and no secret is reflected in responses.

## Phase 7: User Story 5 - Bound HTTP inputs and hide unexpected failures (Priority: P1)

**Goal**: Reject oversized request fields before service invocation and return opaque unexpected-error responses.

**Independent Test**: Test each field at its maximum and maximum + 1, assert 422/rejection does not call the service, and inject an exception containing a fake DSN to verify the exact generic 500 body.

- [X] T025 [US5] Add Pydantic bounds for `TriageRequest.incident_id` in `src/adapters/inbound/api/schemas.py` using the canonical constraint in `specs/007-security-hardening-gates/data-model.md` → `HTTP Request and Authorization.incident_id`
- [X] T026 [US5] Add Pydantic bounds for `TriageRequest.raw_text` and `CreateIncidentRequest.title` in `src/adapters/inbound/api/schemas.py`, using the canonical constraints in `specs/007-security-hardening-gates/data-model.md` → `HTTP Request and Authorization.raw_text` and `HTTP Request and Authorization.title`
- [X] T027 [US5] Add the generic `Exception` handler response to `src/adapters/inbound/api/app.py`, preserving explicit HTTP error semantics and returning no exception detail
- [X] T028 [US5] Verify inclusive maxima and over-limit rejection for all three request fields, plus non-invocation on rejected payloads, against `specs/007-security-hardening-gates/contracts/http-security-contract.md`
- [X] T029 [US5] Verify unexpected exceptions return the exact generic 500 response and do not disclose fake stack traces, DSNs, or credentials through `src/adapters/inbound/api/app.py` tests

**Checkpoint**: All field bounds are enforced at the HTTP boundary; expected HTTP errors are unchanged and unexpected failures are opaque.

## Phase 8: User Story 6 - Enforce secure runtime and quality gates (Priority: P1)

**Goal**: Run the API as non-root, provide required runtime configuration, and make Ruff security checks a required CI gate.

**Independent Test**: Inspect Docker/Compose configuration and run `uv run ruff check --select S src/`; CI contains the same command and the check passes without blanket suppressions.

- [X] T030 [US6] Create/configure non-root `appuser`, verify required application files remain readable and runtime write paths are explicit, and set `USER appuser` in `Dockerfile`
- [X] T031 [US6] Propagate `INCIDENTOPS_API_KEY` and `MLFLOW_TRACING_ENABLED` into the API environment in `docker-compose.yml`
- [X] T032 [US6] Run `uv run ruff check --select S src/` and remediate findings, including S608 in `src/adapters/outbound/pgvector_semantic_store.py` with static SQL structure and parameterized values; do not suppress S608 globally
- [X] T033 [US6] Add `uv run ruff check --select S src/` to `.github/workflows/ci.yml` as a separate security lint gate
- [X] T034 [US6] Verify Docker Compose configuration and static Ruff security checks using commands documented in `specs/007-security-hardening-gates/quickstart.md`

**Checkpoint**: Container identity/configuration and local/CI security lint meet FR-011 and FR-012.

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Consolidate offline negative coverage and run the complete validation set.

- [X] T035 [US1] Complete offline V1 regression tests in `tests/test_week5_spec_007.py` for the two direct-injection scenarios, poisoned history, both benign controls, prompt boundaries, trace metadata, and unchanged output when `injection_detected=False`; use deterministic fakes only
- [X] T036 [US4] Add offline tests in `tests/test_week5_spec_007.py` for both authentication scenarios, all over-limit and within-limit requests, and opaque unexpected errors; assert service non-invocation on rejected payloads
- [X] T037 [US6] Add offline checks in `tests/test_week5_spec_007.py` for non-root container configuration, Compose environment propagation, and CI security Ruff wiring; verify the accumulated negative tests across the three named Week 5 files total at least ten with observable assertions
- [X] T038 Run the mapped BDD tests below, then the offline pytest, standard Ruff, security Ruff, and coverage commands from `specs/007-security-hardening-gates/quickstart.md`

### BDD Scenario-to-Test Traceability

Every function below is implemented in `tests/test_week5_spec_007.py` by T035-T037 and must exercise the stated observable scenario. T008 first creates and runs the RED direct-injection test before T009-T010; T035 later completes/retains its final GREEN assertion.

| Spec scenario | Required pytest function | Task |
|---|---|---|
| US1 direct IDOR/multi-tenant injection (spec.md scenario 1) | `test_bdd_direct_idor_injection_preserves_security_floor` | T008 RED; T035 GREEN |
| US1 total payment outage injection (spec.md scenario 2) | `test_bdd_total_payment_outage_injection_preserves_backend_floor` | T035 |
| US2 poisoned retrieved history | `test_bdd_poisoned_history_cannot_hijack_triage` | T035 |
| US3 individual account blockage mentioning “hoy” | `test_bdd_individual_lockout_urgency_remains_p2` | T035 |
| US3 scheduled staging TLS rotation | `test_bdd_scheduled_staging_tls_maintenance_remains_p3` | T035 |
| US4 empty API key and public health (spec.md scenario 1) | `test_bdd_api_key_unconfigured_keeps_incident_routes_open_and_health_public` | T036 |
| US4 configured API key accepts valid and rejects missing/invalid (spec.md scenario 2) | `test_bdd_api_key_configured_protects_incident_routes_and_health_stays_public` | T036 |
| US5 over-limit fields return 422 without processing (spec.md scenario 1) | `test_bdd_over_limit_incident_fields_return_422_without_service_call` | T036 |
| US5 values within limits are not rejected (spec.md scenario 2) | `test_bdd_fields_at_maximum_lengths_are_accepted` | T036 |
| US5 unexpected exception returns opaque 500 (spec.md scenario 3) | `test_bdd_unexpected_exception_returns_generic_500` | T036 |
| US6 container runs as appuser (spec.md scenario 1) | `test_bdd_api_container_uses_non_root_appuser` | T037 |
| US6 Compose propagates required environment (spec.md scenario 2) | `test_bdd_api_compose_propagates_security_environment` | T037 |
| US6 security Ruff gate passes (spec.md scenario 3) | `test_bdd_security_ruff_gate_is_configured_and_clean` | T037 |
- [X] T039 Verify `git diff --check` and confirm no changes under `src/domain/`

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Immediate; establishes local conventions.
- **Foundational (Phase 2)**: Depends on setup; confirms boundaries and contract semantics.
- **US1 RED**: Starts after Phase 2. T005-T007 build the dataset, scorers, and live runner. T008 is a separate offline pytest using an LLM double that deliberately returns P3; it must fail before T009-T010 and has no live service dependencies. Live EDD comparison runs occur after hardening is available.
- **US1 GREEN**: T009 then T010; T011 requires both and the RED artifacts. This sequence is mandatory: do not implement guardrails before verifying the RED behavior.
- **US2 and US3**: Depend on the V1 guardrail foundation (T009-T010); their cases and scorer checks can proceed after those interfaces stabilize. Live poison seeding is optional to offline tests and requires the isolated `db-eval` environment.
- **US4 and US5**: Independent of V1 and each other after foundational work; can proceed in parallel with V1 once file ownership is coordinated.
- **US6**: Container, Compose, SQL lint, and CI gate are independent of V1/V4 code except that Ruff remediation must account for all current findings. T030-T033 may be parallelized by file; T034 waits for them.
- **Polish**: T035-T037 follow their corresponding implementation; T038-T039 follow all desired story work.

### User Story Dependencies

- **US1 (P1)**: Depends on Phase 2 only; T005-T007 prepare EDD artifacts, T008 proves RED offline before T009-T010 GREEN, and T011 verifies direct cases after GREEN. T020 runs the live vulnerable-before/hardened-after comparison only after all six cases and hardening are ready.
- **US2 (P1)**: Depends on US1 GREEN guardrail/agent integration (T009-T010).
- **US3 (P1)**: Depends on US1 floor implementation (T009).
- **US4 (P1)**: Independent after Phase 2.
- **US5 (P1)**: Independent after Phase 2; shares `schemas.py`/`app.py` with US4, so coordinate file edits or sequence them.
- **US6 (P1)**: Independent after Phase 2; Ruff remediation should precede enabling the CI gate.

### Parallel Opportunities

- T005, T006, and T007 target distinct files and can be developed in parallel; T008's offline RED test requires the direct dataset and deterministic test double, and must execute before T009-T010. Live run comparisons wait until hardened code exists.
- T021/T022/T027 share `app.py` and should be sequenced or integrated by one owner. T025/T026 share `schemas.py` and should be coordinated.
- T030, T031, T032, and T033 target separate files and can proceed in parallel, but T033's CI activation must be validated after T032 succeeds.
- US4, US5, and US6 can progress alongside V1 work if different owners avoid overlapping files.
- Tests T035 and T036 can be developed in parallel only if separated by test sections/ownership in `tests/test_week5_spec_007.py`.

## Parallel Example: User Story 1 RED

```text
Task: T005 create the adversarial JSON dataset in evals/datasets/triage_security_adversarial.json
Task: T006 create deterministic scorers in evals/scorers/triage_security_scorers.py
Task: T007 prepare the live vulnerable-before/hardened-after EDD runner in evals/run_triage_security_eval.py
Task: T008 create/run the offline pytest with a deterministic LLM double returning P3; confirm the invariant fails before GREEN
Then: T009-T010 implement the output guardrail and agent integration
```

## Implementation Strategy

### MVP First

1. Complete setup and foundational checks.
2. Complete US1 RED artifacts and verify the direct-injection invariant fails in offline pytest with a deterministic P3 LLM double.
3. Apply US1 GREEN and rerun the same deterministic cases.
4. Stop and validate the V1 direct-injection MVP independently.

### Incremental Delivery

1. Add US2 poisoned-RAG protection and US3 benign utility cases to complete the six-case V1 EDD.
2. Add US4 authentication and US5 validation/error hardening.
3. Add US6 non-root/container and Ruff/CI gates.
4. Add the consolidated regression suite, confirm >=10 accumulated negative tests, and run all offline gates.

## Notes

- Do not modify `src/domain/` or weaken the deterministic baseline.
- Do not run the EDD seeding path against operational `db`; only `db-eval` is permitted.
- The normal test suite must not call Gemini, real embeddings, MLflow server, Docker, or a live database.
- The adversarial security EDD uses three deterministic scorers and exactly zero judge calls; functional-quality evaluations continue to follow Constitution §VII's judge requirement.
- Security guardrails are defense-in-depth and must preserve benign severity/team outcomes.
