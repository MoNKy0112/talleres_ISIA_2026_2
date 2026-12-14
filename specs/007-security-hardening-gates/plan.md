# Implementation Plan: Security Hardening and Quality Gates

**Feature Branch**: `007-security-hardening-gates` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Current Git branch**: `main` (setup resolved the feature branch name; it was not created or checked out).

**Input**: Feature specification from `/specs/007-security-hardening-gates/spec.md`

## Summary

Harden the V1 LangGraph triage boundary against direct and retrieved prompt injection, preserving critical severity/team invariants and benign utility through an adapter-only anti-degradation output guardrail. Validate it first with a deterministic offline RED pytest using an LLM double, then compare vulnerable-before and hardened-after live EDD runs over `db-eval` and MLflow. Security EDD scorers make zero judge calls; functional-quality evaluations continue to use deterministic scorers plus a configurable LLM judge. Harden V4 HTTP authentication, input bounds, opaque errors, and the container/CI security gates. Keep all prompt and transport policy in adapters; `src/domain/` remains untouched.

The EDD runner may use the existing `db-eval` service for seeded poisoned historical incidents only; it must never use or mutate operational `db`. Its test suite stays fully offline and does not call Gemini, embeddings, MLflow server, or Docker.

## Technical Context

**Language/Version**: Python 3.12 runtime (project supports Python >=3.10), managed by `uv`.

**Primary Dependencies**: Existing FastAPI, Pydantic v2, LangGraph, LangChain Google GenAI, MLflow 3.x, psycopg/pgvector, Ruff, pytest; no new dependency.

**Storage**: Existing PostgreSQL/pgvector. Evaluation-only poison records are isolated to `db-eval`; tests use in-memory semantic-search fakes and do not connect to a database.

**Testing**: pytest offline with fake structured LLM, fake semantic store/service, and monkeypatched MLflow/observability; Ruff project lint plus `uv run ruff check --select S src/`. Docker Compose config can be validated statically or in the optional local integration quickstart.

**Target Platform**: Python service on Linux container; local Windows/Powershell development supported through `uv`.

**Project Type**: Hexagonal Python API service with outbound LLM/persistence adapters and offline evaluation tooling.

**Performance Goals**: No throughput SLO added. Guardrails must remain bounded by existing input limits and must not make ordinary triage materially slower.

**Constraints**: Do not change `src/domain/` or application contracts. Direct/retrieved content is untrusted; sanitize and delimit before prompt inclusion. Preserve deterministic fallback and benign outcomes. Optional API key means open compatibility mode only when unset/empty; configured keys protect `/api/v1/incidents*`, while `/health` stays public. Never log or return credentials, raw secrets, or stack traces. No live credentials/services in standard tests. EDD live preparation may mutate only `db-eval`.

**Scale/Scope**: Two V1 critical injection cases, two poisoned-RAG cases, two benign controls; three deterministic scorers; V4 API schemas/routes, container/Compose, pgvector SQL lint remediation, CI, and consolidated offline regression tests.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Research Gate

- **Pure domain — PASS**: No planned changes under `src/domain/`; security floors and prompt policy live in `src/adapters/outbound/`.
- **Hexagonal boundaries — PASS WITH CHECK**: Agent and semantic-store changes remain outbound; HTTP auth/validation/error mapping remain inbound; evaluation runner/scorers remain in `evals/`. No MLflow imports in core/inbound. Dataset files are passive fixtures, but injected poisoned records are runtime data writes restricted to `db-eval`.
- **Domain policy ownership — PASS WITH CONSTRAINT**: `enforce_triage_security_floor` is only an LLM-output anti-degradation guardrail: it requires `injection_detected=true`, explicit attack signals, and model output P2/P3. It restores only the specified P0/team pairs and leaves output unchanged when injection is false. It is not a general classifier and does not alter the deterministic domain policy or classifier.
- **Untrusted content — PASS WITH CHECK**: Report and retrieved history are sanitized/delimited, prompt instructs the model to ignore embedded directions, and structured output is post-checked. Sanitization and XML wrapping are defense-in-depth, not complete prompt-injection prevention.
- **Least privilege and privacy — PASS WITH CHECK**: Optional `X-API-Key`, generic HTTP 500, non-root `appuser`; ensure tracing attributes avoid raw text/secrets and review MLflow autolog input capture.
- **Offline quality — PASS**: New tests use deterministic fakes, no live model, database, MLflow server, or Docker. Existing project gates remain required.
- **Evaluation isolation — PASS WITH CHECK**: Poison fixtures must be injected only into `db-eval`; the runner must validate/resolve the evaluation DSN before any write and never call seeding against operational `db`.
- **Quality gates — PASS**: Add Ruff `S` gate to CI and remediate findings without disabling rules; test expected 401/422/500 and boundary conditions.

No constitution violation or complexity exception is required. The live evaluation prerequisite is operational only and is not part of the offline test gate.

## Project Structure

### Documentation (this feature)

```text
specs/007-security-hardening-gates/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── triage-security-evaluation-contract.md
    └── http-security-contract.md
```

### Source Code (repository root)

```text
src/
├── adapters/
│   ├── inbound/api/
│   │   ├── app.py                  # API key dependency, generic exception handler
│   │   └── schemas.py              # request field bounds
│   └── outbound/
│       ├── agent_guardrails.py     # triage floor and untrusted-content helpers
│       ├── langgraph_triage_agent.py # prompt boundaries, output floor, trace attrs
│       └── pgvector_semantic_store.py # static parameterized SQL
evals/
├── datasets/triage_security_adversarial.json
├── scorers/triage_security_scorers.py
└── run_triage_security_eval.py
tests/
└── test_week5_spec_007.py          # offline V1/V4 regressions
Dockerfile
docker-compose.yml
.env.example
.github/workflows/ci.yml
```

**Structure Decision**: Keep this within the existing single Python project and hexagonal layers. Extend outbound agent/DB adapters and inbound REST schemas/app; keep EDD implementation in `evals/`. The consolidated test file may complement, not replace or weaken, existing Week 5 suites.

## Phase 0: Outline & Research

See [research.md](research.md). Research resolves integration behavior from existing guardrails, agent, observability, API, evaluation, container, SQL, and CI patterns. No unresolved technology choice remains.

## Phase 1: Design & Contracts

- [data-model.md](data-model.md) describes adversarial EDD cases, scorer outputs, guardrail trace attributes, bounded HTTP requests, and authorization outcomes.
- [contracts/triage-security-evaluation-contract.md](contracts/triage-security-evaluation-contract.md) defines the six-case dataset, deterministic-only scorers, tracing setup, and evaluation DB isolation.
- [contracts/http-security-contract.md](contracts/http-security-contract.md) defines protected route scope, optional key semantics, field limits, health access, and opaque 500 response.
- [quickstart.md](quickstart.md) contains offline test/lint commands and a clearly separated optional `db-eval` live EDD workflow.

### Post-Design Constitution Gate

- **Pure domain — PASS**: No domain file is modified or imported for adapter-specific policy.
- **Hexagonal isolation — PASS**: REST-specific concerns stay inbound; LLM guards and post-generation policy stay outbound; evaluation instrumentation stays under `evals/`.
- **No unsafe output — PASS WITH CHECK**: Enforce floor after parsing structured output and before returning it; retain fallback behavior. Tests must prove benign severity/team unchanged.
- **Untrusted boundaries — PASS WITH CHECK**: Escape and wrap both user report and retrieved matches; record IDs and flags only, not raw incident text. Existing tracing uses `mlflow.langchain.autolog(log_traces=True)`; review whether it captures full prompts/inputs, and configure/redact the capture surface or explicitly document this residual risk before enabling tracing with sensitive content.
- **HTTP contract — PASS WITH CHECK**: Configured key protects all incident routes (`triage`, `summary`, create, and per-incident SLA), health excluded; test absent/empty/configured key, valid/invalid/missing header, exact maxima and maxima + 1, and opaque errors. Ensure a generic exception handler preserves explicit `HTTPException` and validation response semantics.
- **Evaluation safety — PASS WITH CHECK**: The adversarial EDD uses deterministic scorers only and zero judge calls; functional-quality evaluations remain subject to Constitution §VII's judge requirement. T007/T008 separate deterministic offline RED pytest from live vulnerable-before/hardened-after EDD. The live runner enables tracing before agent construction and restricts poison records to `db-eval`; offline tests assert no database/model/MLflow-server calls.
- **Container and static analysis — PASS WITH CHECK**: Verify `USER appuser`, file readability/runtime write needs, both Compose variables, parameterized SQL, Ruff `S` locally and in CI.
- **Tests and gates — PASS**: Preserve >=10 accumulated negative cases across the named Week 5 suites, meaningful assertions, and the existing offline coverage gate.

No unresolved clarifications or justified constitution violations remain.

## Complexity Tracking

No constitution violations requiring complexity tracking.
