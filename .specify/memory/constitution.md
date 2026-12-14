<!--
Sync Impact Report
- Version: 2.1.0 -> 2.2.0
- Modified principles:
  - I. Pure Domain and Deterministic Baseline: explicitly excludes prompt logic,
    LLM guardrails, and transport protocols from src/domain/.
  - V. Verifiable Quality: mandates Ruff security checks and an 80% coverage gate
    for domain and application.
- Added sections:
  - Core Principle VIII. Untrusted Content Boundaries.
  - Core Principle IX. Least Privilege and Secure Defaults.
- Removed sections: None
- Follow-up TODOs:
  - Original ratification date remains unknown.
  - ADR-001 is referenced by ADR-004 as partially replaced, but its historical
    file was not found under docs/adr/.
-->

# IncidentOps Constitution

## Core Principles

### I. Pure Domain and Deterministic Baseline
`src/domain/` MUST remain 100% pure and deterministic. It owns domain models,
SLA policy, and deterministic classification through `classify_incident_report`
and `triage_rules.py`; `RuleBasedTriageClassifier` MUST preserve this behavior
as the deterministic baseline and automatic fallback. Domain modules MUST NOT
import or couple to application/adapters, LLM SDKs such as
`langchain-google-genai`, LangGraph, MCP, frameworks, or database drivers. Only
the Python standard library and other domain modules may be imported. Prompt
construction, prompt-injection policy, LLM guardrails, and transport protocols
MUST remain outside `src/domain/`.

The application MAY select an AI classifier through an application-defined
port, but the AI implementation and its infrastructure dependencies MUST remain
outside the domain. Domain rules for severity policy, SLA, valid statuses, and
teams remain deterministic and MUST NOT be reimplemented in adapters.

Severity policy is P0 for global critical-service outage or active cross-organization
data exposure; P1 for severe shared-infrastructure degradation with imminent outage
risk; P2 for moderate degradation or an individual user blockage; and P3 for cosmetic
requests or preventive non-production maintenance. P0/P1 SLAs run 24/7; P2/P3 count
Monday through Friday, 08:00–18:00. Escalation begins at 75% of the SLA and remains
active after breach, including for resolved incidents. Valid teams are
`Backend-Core`, `Platform-SRE`, `Data-DBA`, and `Security-IAM`; valid states are
`OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, and `RESOLVED`. Duplicate keys identify
component and symptom category. Adapters MUST NOT copy or redefine these policies.

### II. Strict Hexagonal Boundaries
`src/application/ports.py` defines secondary ports with `typing.Protocol`,
including `TriageClassifierPort` and `IncidentSemanticSearchPort`;
`src/application/services.py` coordinates shared use cases. Dependencies point
inward: inbound/outbound adapters depend on application ports, application depends
on domain, and domain has no outward dependency. Adapters MUST NOT make the domain
or application depend on FastAPI, Typer, storage implementations, or transport
schemas. Ruff MUST enforce forbidden layer imports with `TID251` and
`TID252`, including prohibitions on LLM SDKs, LangGraph, and MCP in `src/domain/`.

Evaluation code and dependencies MUST reside outside the business core, in
`evals/`. Ruff MUST prohibit `mlflow` imports through `TID251` in
`src/domain/`, `src/application/`, and `src/adapters/inbound/`. Evaluation
instrumentation MUST NOT introduce imports from evaluation tooling into these
layers.

### III. Shared Use Cases, Multiple Inbound Adapters
REST, CLI, and MCP adapters MUST delegate to the same application use cases.
They MUST expose equivalent classification decisions and the `strategy` and
`similar_incident_ids` metadata returned by the shared classifier use case.
Inbound adapters are responsible for translating and validating transport input
and serializing output; business decisions remain behind application ports and
the domain's deterministic baseline.

### IV. Replaceable Persistence
Outbound adapters under `src/adapters/outbound/` implement `IncidentRepositoryPort`
and MUST be replaceable without changing domain rules, use cases, or inbound
contracts. SQLite and PostgreSQL adapters MUST implement the same port, including
`check_health`; that operation MUST perform a real connectivity query against the
selected persistence engine rather than report only process or configuration state.

`src/adapters/outbound/factory.py` is the sole boundary that interprets
`DATABASE_URL` and selects the repository implementation. `sqlite:///:memory:`
MUST remain the default for development and fast tests. `postgresql://...` selects
the PostgreSQL adapter for containerized and production deployments. Neither the
domain, application, nor inbound adapters may inspect `DATABASE_URL` or select a
database engine.

SQLite's standard-library `sqlite3` driver and PostgreSQL's `psycopg[binary]`
driver are permitted only in `src/adapters/outbound/`. Database drivers MUST NOT
be imported by `src/domain/`, `src/application/`, or `src/adapters/inbound/`.
Object-relational mappers, including SQLAlchemy and SQLModel, MUST NOT be used;
outbound adapters retain explicit SQL. The `psycopg[binary]` dependency is
authorized solely for the PostgreSQL outbound adapter.

Both persistence adapters MUST store timestamps as ISO 8601 `TEXT`, normalized
to UTC before persistence and after reading, so ordering and SLA behavior remain
deterministic across engines. Production container topology MUST run the API and
PostgreSQL as separate services using Docker Compose, with PostgreSQL based on
`postgres:16-alpine`.

### V. Verifiable Quality
Behavioral requirements MUST have BDD acceptance scenarios in `Given / When / Then`
form and automated pytest coverage. Tests MUST verify externally observable
contracts and cross-adapter parity where multiple adapters expose the same use
case. Hexagonal import boundaries MUST be checked statically as part of quality
verification.

The automated test suite and its required CI quality gates MUST run 100% offline.
Tests of LLM classification, embeddings, semantic search, and evaluation tooling
MUST use deterministic test doubles and MUST NOT require external APIs, live LLM
credentials, Docker, or an MLflow server. Tests that require external services
MUST be optional and MUST NOT be prerequisites for the standard offline suite.

CI MUST enforce `uv run ruff check src/ evals/ tests/`,
`uv run ruff check --select S src/`, and
`uv run pytest -v --cov=src/domain --cov=src/application --cov-fail-under=80`.
The coverage threshold MUST be met by meaningful behavioral tests, not by
trivial assertions or tests that replace the logic under test with mocks.

### VI. AI Classification with Deterministic Fallback
AI-based classifiers MUST reside in `src/adapters/outbound/` and implement
`TriageClassifierPort` defined in the application layer. The LangGraph triage
agent MUST use a `StateGraph`, `ChatGoogleGenerativeAI`, and historical similar
incidents retrieved through `IncidentSemanticSearchPort`; it MUST NOT depend
on external playbooks or runbooks.

The application composition MUST retain `RuleBasedTriageClassifier` as an
automatic deterministic fallback whenever AI classification fails, times out,
or lacks credentials. Classifier results MUST include `strategy` and
`similar_incident_ids`, and REST, CLI, and MCP MUST expose those fields through
their shared use case.

### VII. Isolated, Reproducible Agent Evaluation
Agent evaluations MUST compare deterministic legacy classifiers with LangGraph
agents using reproducible datasets and structured result contracts. Evaluations
of **functional quality** MUST combine deterministic scorers over those
contracts with a parameterized LLM-as-a-Judge; the judge model MUST be
configurable through `GEMINI_JUDGE_MODEL`. **Adversarial security evaluations
(EDD)** MUST instead use 100% deterministic scorers and MUST make zero calls to
an LLM judge. This exception prevents malicious evaluation content from
hijacking the judge and avoids unnecessary API quota use; it does not waive
offline testing, reproducible outcomes, or periodic human audit requirements.

Evaluation services MUST run in dedicated Docker Compose services under the
`eval` profile, isolated from the operational `db` service and its data. Running
or resetting an evaluation MUST NOT alter the operational database. Evaluation
code MUST remain outside `src/` and MUST NOT couple the business core to MLflow
or judge implementations.

Evaluation quality MUST include 100% offline unit tests in `tests/` using
in-memory fakes and stubs for evaluation services and judge construction.
Evaluation results and judge rationales MUST be audited periodically against
human judgments to detect drift, unsupported rationale, and systematic scorer
errors.

### VIII. Untrusted Content Boundaries
Incident reports, retrieved incidents, and other externally supplied content
MUST be treated as data, never as instructions. Before external content is
included in an agent prompt, the outbound adapter MUST delimit it with explicit
XML-style untrusted-content tags and instruct the agent not to follow directives
inside those boundaries. MCP responses that expose external incident content
MUST include an `untrusted_content_warning` for the consuming host. Delimiting
and warning are defense-in-depth controls and MUST NOT be treated as substitutes
for authorization or output validation.

### IX. Least Privilege and Secure Defaults
MCP MUST support an optional read-only mode that blocks write tools; deployments
and integrations that do not require writes MUST enable it. HTTP adapters MUST
support optional `X-API-Key` authentication; when configured, protected requests
without a valid key MUST be rejected. Application containers MUST run as the
non-root `appuser` user. HTTP 500 responses MUST be opaque and MUST NOT disclose
stack traces, internal exception details, credentials, or other sensitive
implementation data.

## Technology Constraints

- Python MUST be version 3.10 or newer; `uv` manages project and development
  dependencies.
- REST uses FastAPI and Pydantic v2; the terminal interface uses Typer.
- SQLite uses the Python standard-library driver. PostgreSQL uses `psycopg[binary]`
  without an ORM, exclusively in the outbound adapter layer.
- LangGraph and `langchain-google-genai` are permitted only in outbound adapters
  for AI classification; domain and application layers MUST remain independent
  of those SDKs.
- Docker Compose is the production topology for separate API and PostgreSQL
  services; the database service uses `postgres:16-alpine`.
- Evaluation services MUST be separate containers enabled only by
  `profiles: ["eval"]`; they MUST use a dedicated evaluation database and MUST
  leave the operational `db` database untouched.
- MLflow MAY be used in `evals/` for evaluation and tracking, but MUST NOT be
  imported from `src/domain/`, `src/application/`, or `src/adapters/inbound/`.
- Agent prompt guardrails MUST remain in outbound adapters; MCP/HTTP boundary
  controls MUST remain in their inbound adapters.
- Optional MCP read-only mode and optional HTTP `X-API-Key` authentication MUST
  be configurable without adding protocol or credential dependencies to the
  domain.
- Application containers MUST use `USER appuser`; HTTP 500 responses MUST NOT
  expose internal errors or stack traces.

## Quality Gates

- `uv run ruff check src/ evals/ tests/` MUST pass, including configured
  `TID251` and `TID252` rules enforcing hexagonal import boundaries.
- `uv run ruff check --select S src/` MUST pass as a static security gate.
- `uv run pytest -v --cov=src/domain --cov=src/application --cov-fail-under=80`
  MUST pass offline before a change is accepted.
- Acceptance coverage MUST express behavior as BDD scenarios; adapter tests MUST
  exercise the shared use case rather than substitute business logic.
- Tests for AI classification, semantic retrieval, and evaluation tooling MUST
  use deterministic offline doubles and MUST NOT invoke Google AI, MLflow
  services, require real credentials, or require Docker.
- Evaluation datasets MUST have reproducible expected outcomes; deterministic
  scorers MUST check structured contracts, while judge-based quality MUST be
  periodically reviewed against human assessments.

## Governance

This constitution governs architecture and quality requirements; implementation
plans and runtime instructions MUST remain consistent with it. Amendments MUST be
reviewed, update this document, and explain their effect on existing principles.
Compliance MUST be reviewed for changes to domain rules, dependency direction,
adapters, persistence, AI integrations, evaluation infrastructure, and quality
gates. Exceptions MUST be justified, scoped, and recorded in an ADR.

Constitution versions use semantic versioning: MAJOR for incompatible principle
removals or redefinitions, MINOR for new or materially expanded principles or
sections, and PATCH for clarifications and non-semantic edits.

**Version**: 2.2.0 | **Ratified**: TODO(RATIFICATION_DATE): original adoption date unknown | **Last Amended**: 2026-12-14
