# Tasks: LangGraph Triage Agent

**Input**: Design documents from `/specs/005-langgraph-triage-agent/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`

**Organization**: Tasks are ordered by implementation layer as requested: Domain → Application → Outbound adapters and factory → Inbound REST/CLI/MCP → Offline BDD tests → Ruff/pytest verification. Story labels map each task to its primary user story; shared-layer tasks are assigned to the earliest story they enable.

**Parallelization rule**: `[P]` appears only where tasks touch different files and have no unmet dependency. Tasks editing a shared file are serialized with explicit `(depends on Txxx)` references.

## Phase 1: Setup

**Purpose**: Confirm the implementation work targets the approved feature design and existing project structure.

- [X] T001 Confirm `specs/005-langgraph-triage-agent/plan.md`, `specs/005-langgraph-triage-agent/research.md`, `specs/005-langgraph-triage-agent/data-model.md`, and both files under `specs/005-langgraph-triage-agent/contracts/` are the implementation references; do not add new runtime dependencies unless the design is updated.

## Phase 2: Foundational

**Purpose**: No separate infrastructure changes are needed; existing project dependencies, test configuration, and Ruff boundary files are in place. The ordered layer tasks below establish the required shared contracts before adapter work.

## Phase 3: Domain — compatible classification result (US1)

**Goal**: Preserve deterministic domain behavior while adding backward-compatible result metadata.

**Independent Test**: Existing domain classification tests and constructors continue to work; new results default to heuristic strategy and no similar IDs.

- [X] T002 [US1] Extend `TriageResult` in `src/domain/models.py` with `strategy: str = "heuristic"` and immutable `similar_incident_ids: tuple[str, ...] = ()`, preserving existing field order/constructor compatibility; follow canonical constraints in `specs/005-langgraph-triage-agent/data-model.md` (`TriageResult.strategy`, `TriageResult.similar_incident_ids`).
- [X] T003 [US1] Confirm `src/domain/triage_rules.py` still delegates classification to its existing deterministic rules and constructs `TriageResult` without AI or adapter imports; preserve the default `"heuristic"` strategy from `data-model.md` (`TriageResult.strategy`).

## Phase 4: Application — classifier port and shared use case (US1)

**Goal**: Route both direct triage and incident creation through one injectable classifier abstraction.

**Independent Test**: With a fake classifier, both application methods call it after validating inputs; without injection, existing deterministic behavior remains.

- [X] T004 [US1] Add `TriageClassifierPort` with `classify(incident_id: str, raw_text: str) -> TriageResult` to `src/application/ports.py`; depend on the domain result type only (depends on T002).
- [X] T005 [US1] Add the optional `triage_classifier` dependency to `IncidentService` and route both `triage_incident` and `create_incident` through it, retaining `classify_incident_report` when omitted; in `src/application/services.py`, preserve validation-before-classification and copy classification strategy/history metadata into the creation result (depends on T004; follow `data-model.md`: `TriageResult.strategy`, `TriageResult.similar_incident_ids`, `IncidentCreatedResult.strategy`, `IncidentCreatedResult.similar_incident_ids`).

## Phase 5: Outbound adapters and factory (US1, US2)

**Goal**: Implement deterministic and LangGraph classifiers, optional semantic context, validated model output, and credential-aware composition.

**Independent Test**: Use in-memory semantic-search and LLM doubles to prove successful agent classification, empty/error search continuation, and deterministic fallback.

- [X] T006 [US2] Implement `RuleBasedTriageClassifier` in `src/adapters/outbound/langgraph_triage_agent.py` as an adapter over `classify_incident_report`, supporting `"heuristic"` for direct use and `"heuristic_fallback"` when invoked by agent fallback; preserve the `TriageResult.strategy` and `TriageResult.similar_incident_ids` rules in `data-model.md`.
- [X] T007 [US1] In `src/adapters/outbound/langgraph_triage_agent.py`, implement LangGraph `StateGraph` state and the `retrieve_similar_incidents` node using `IncidentSemanticSearchPort` with `only_open=False`, `limit=3`, and `min_similarity=0.45`; carry IDs locally, omit them from the model prompt, and continue on absent port, empty results, or search exceptions (depends on T006).
- [X] T008 [US1] In `src/adapters/outbound/langgraph_triage_agent.py`, implement `reason_triage` with `ChatGoogleGenerativeAI.with_structured_output(...)` and put reusable redaction in `src/adapters/outbound/sensitive_data.py`; redact API keys, Bearer tokens, `password=...` and `secret=...` assignment values, email addresses, and phone numbers (7–15 digits, optional leading `+`, spaces, parentheses, or hyphens) to `[REDACTED]` before Gemini prompt, semantic-query, and embedding requests (including indexing/search in `src/adapters/outbound/pgvector_semantic_store.py`); request structured output using only domain-provided `SeverityLevel` (`P0`–`P3`) and team-name literals (`RecommendedTeam` in the current domain model) plus sanitized report/history context, without restating or duplicating deterministic severity policy in `src/domain/triage_rules.py`; strictly validate returned literals against domain types before producing `strategy="langgraph_agent"` (depends on T007; follow `specs/005-langgraph-triage-agent/data-model.md` for `TriageResult.severity` and `TriageResult.recommended_team`).
- [X] T009 [US2] Add conditional graph edges and `fallback_rule_based` in `src/adapters/outbound/langgraph_triage_agent.py` so missing `GEMINI_API_KEY`, provider error/timeout, or invalid severity/team invokes the deterministic adapter and yields `"heuristic_fallback"`; do not trigger fallback solely for semantic-search failure (depends on T008; same-file ordering is explicit).
- [X] T010 [US1] Update `create_incident_service()` in `src/adapters/outbound/factory.py` to inject `LangGraphTriageAgent` when `GEMINI_API_KEY` is present and `RuleBasedTriageClassifier` in fallback mode when absent; the no-key factory path MUST return `strategy="heuristic_fallback"`, while `"heuristic"` remains reserved for the domain default and direct/legacy deterministic calls; wire available semantic search through its port and preserve repository/duplicate-detector composition (depends on T009).

## Phase 6: Inbound REST, CLI, and MCP (US3)

**Goal**: Preserve existing contracts and expose classification metadata consistently across all channels.

**Independent Test**: Equivalent inputs return equivalent classification fields and new metadata; whitespace-only inputs fail before classifier/search/storage with channel-specific errors.

- [X] T011 [US3] Add `strategy` and `similar_incident_ids` to direct-triage `TriageResponse`, and `triage_strategy` and `similar_incident_ids` to creation `IncidentCreatedResponse` in `src/adapters/inbound/api/schemas.py`; preserve all existing response fields (depends on T002 and T005; follow `data-model.md`: `TriageResult.strategy`, `TriageResult.similar_incident_ids`, `IncidentCreatedResult.strategy`, `IncidentCreatedResult.similar_incident_ids`).
- [X] T012 [US3] Update `src/adapters/inbound/api/app.py` to compose the application service through `create_incident_service()` and serialize `strategy` plus `similar_incident_ids` for direct triage and `triage_strategy` plus `similar_incident_ids` for full creation, preserving existing HTTP status/error contracts and validation-before-use-case behavior (depends on T010, T011).
- [X] T013 [US3] Update `src/adapters/inbound/cli.py` to use outbound factory composition and emit `strategy` plus `similar_incident_ids` for `triage`, and `triage_strategy` plus `similar_incident_ids` for `create`, preserving existing JSON fields and exit code 1 for blank input (depends on T010; only this task edits `src/adapters/inbound/cli.py`).
- [X] T014 [US3] Update `src/adapters/inbound/mcp_server.py` to retain factory composition, expose `strategy`/`similar_incident_ids` for `triage_incident` and `triage_strategy`/`similar_incident_ids` for `create_incident`, preserve all prior response fields and controlled blank-input errors, and revise both tool docstrings to document the exact field names, semantic-memory context, and deterministic fallback behavior (depends on T010; only this task edits `src/adapters/inbound/mcp_server.py`).

## Phase 7: Offline BDD acceptance tests (US1, US2, US3)

**Goal**: Verify five end-to-end business scenarios with deterministic test doubles, including direct MCP parity.

**Independent Test**: Run the dedicated feature test module with no network, real credentials, or Docker.

- [X] T015 [US1] Add five isolated Given/When/Then acceptance scenarios in `tests/test_spec_005_triage_agent.py` using an in-memory `IncidentSemanticSearchPort` double and deterministic fake structured LLM: (1) paraphrased P0 payment outage, (2) open/resolved semantic context with exact query arguments and no more than three IDs, (3) empty and failing semantic search continues using report text, (4) missing credentials/provider error-timeout/invalid literals use deterministic fallback, and (5) whitespace validation plus REST/CLI/MCP parity—including direct MCP `triage_incident` and `create_incident`, exact field names, and backward-compatible response fields. For the redaction case, inject a known API secret and email into the report and assert offline that the prompt captured by the fake LLM contains `[REDACTED]` but neither injected value (depends on T002–T014; follow `specs/005-langgraph-triage-agent/data-model.md` for each constrained classification/metadata field).

## Phase 8: Ruff and pytest verification (US1, US2, US3)

**Purpose**: Verify import boundaries, lint, feature acceptance, and the complete offline regression suite.

- [X] T016 Run `uv run ruff check src/` and resolve any violations without weakening `src/domain/`, `src/application/`, or `src/adapters/inbound/` bans (depends on T002–T014).
- [X] T017 Run `uv run pytest tests/test_spec_005_triage_agent.py -q` and `uv run pytest -v`; confirm the new BDD scenarios and existing Week 2/Week 3 tests pass offline (depends on T015 and T016).

## Dependencies & Execution Order

### Phase dependencies

- Setup (Phase 1) precedes all implementation tasks.
- Domain (Phase 3) precedes application (Phase 4).
- Application precedes outbound adapters and factory (Phase 5).
- Outbound composition precedes inbound adapters (Phase 6).
- All implementation layers precede BDD acceptance (Phase 7).
- Ruff and full pytest verification (Phase 8) follow implementation and BDD tests.

### User story dependencies

- **US1 — Accurate classification with historical context (P1)**: T002–T008, T010–T012, T015–T017. Can be delivered as the MVP once a successful agent path and its REST response are verified.
- **US2 — Reliable response when intelligent classification is unavailable (P1)**: T002–T006, T009–T010, T015–T017. Depends on the shared result and classifier setup; its tests cover direct rule mode and agent fallback.
- **US3 — Consistent and safe classification across channels (P1)**: T002, T004–T005, T010–T017. Depends on application and factory contracts before adapter parity can be established.

The stories are behaviorally distinct but implementation tasks share the same result, service, graph, and adapters; do not implement story phases concurrently against those shared files.

### Shared-file dependencies

- `src/domain/models.py`: T002 only; T003 depends on T002.
- `src/application/ports.py`: T004 only; `src/application/services.py`: T005 only, after T004.
- `src/adapters/outbound/langgraph_triage_agent.py`: T006 → T007 → T008 → T009, all sequential because they edit the same file.
- `src/adapters/outbound/factory.py`: T010 follows classifier completion.
- `src/adapters/inbound/api/schemas.py`: T011 before API serialization task T012.
- `src/adapters/inbound/cli.py`: T013 only; `src/adapters/inbound/mcp_server.py`: T014 only.
- `tests/test_spec_005_triage_agent.py`: T015 only.

### Parallel opportunities

- After T002, the independent domain check T003 and application-port work T004 can proceed in parallel (different files).
- After T009, API schema work T011 may proceed in parallel with factory-dependent CLI/MCP updates only once T010 completes; CLI (T013) and MCP (T014) edit different files and may proceed in parallel.
- T016 lint may run after source implementation while T015 acceptance tests are authored, but final pytest T017 waits for both.
- No `[P]` marker is assigned to tasks sharing files or to work with unmet dependencies.

## Implementation Strategy

### MVP first

1. Complete T001–T010 to establish the domain, application port, agent/fallback, and composition.
2. Complete T011–T012 for the direct REST happy path.
3. Verify US1 independently with the successful paraphrased payment classification and semantic-context fake.

### Incremental delivery

1. Add deterministic failure handling and verify US2 fallback cases.
2. Complete CLI and MCP response parity and verify US3, including actual MCP tool invocation.
3. Run the full offline acceptance suite, Ruff boundary check, and all regressions.

## Completion Criteria

- All tasks T001–T017 are complete.
- All five offline BDD scenarios pass, as do the pre-existing tests.
- `uv run ruff check src/` and `uv run pytest -v` pass.
- REST/CLI/MCP response fields remain backward-compatible and expose the new metadata.
